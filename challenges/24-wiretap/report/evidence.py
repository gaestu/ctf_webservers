"""Creates ten minutes of network traffic and the matching answers from a seed.

Three hosts take part: a gateway that forwards HTTP requests, the application
(Node.js with Express and node-postgres) and its PostgreSQL server. The
messages follow a recording of the real programs.

The same seed always gives the same files and answers.
"""
import base64
import hashlib
import heapq
import json
import random
import struct
from datetime import datetime, timezone

LENGTH = 600
STATIONS = ["harbour-mill", "north-quay", "crow-hill", "saltmarsh", "upper-lock", "glass-pier", "fennel-moor",
            "old-beacon", "tern-island", "white-bridge", "juniper-pass", "lower-ferry", "stone-weir", "amber-point"]
QUANTITIES = ["temperature", "dew_point", "humidity", "wind_speed"]
UNITS = {"temperature": ("C", "F"), "dew_point": ("C", "F"), "humidity": ("%", "%"), "wind_speed": ("m/s", "mph")}
LOOKUP = "SELECT id, name FROM stations WHERE slug = $1"
READING = ("SELECT tenths, taken_at FROM readings WHERE station_id = $1 AND quantity = $2 "
           "ORDER BY taken_at DESC LIMIT 1")
PARAMETERS = [("in_hot_standby", "off"), ("integer_datetimes", "on"), ("TimeZone", "UTC"),
              ("IntervalStyle", "postgres"), ("is_superuser", "off"), ("application_name", ""),
              ("default_transaction_read_only", "off"), ("scram_iterations", "4096"), ("DateStyle", "ISO, MDY"),
              ("standard_conforming_strings", "on"), ("session_authorization", "weather"),
              ("client_encoding", "UTF8"), ("server_version", "17.6"), ("server_encoding", "UTF8")]
FIN, SYN, RST, PSH, ACK = 1, 2, 4, 8, 16


# --- Network -----------------------------------------------------------------

def checksum(data):
    data += b"\0" * (len(data) % 2)
    total = sum(struct.unpack(f"!{len(data) // 2}H", data))
    while total >> 16:
        total = (total & 0xFFFF) + (total >> 16)
    return ~total & 0xFFFF


class Host:
    def __init__(self, address, mac):
        self.address, self.mac = address, mac
        self.raw = bytes(map(int, address.split(".")))


class Capture:
    """Collects packets and writes them as a pcap file, sorted by time."""

    def __init__(self, rng, start):
        self.rng, self.start, self.packets = rng, start, []

    def add(self, time, source, target, segment):
        self.packets.append((time, len(self.packets), source, target, segment))

    def write(self):
        """Returns the file and the frame number of every packet."""
        data = [struct.pack("<IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, 262144, 1)]
        frames = {}
        for number, (time, index, source, target, (identity, segment)) in enumerate(sorted(
                self.packets, key=lambda packet: packet[:2]), start=1):
            frames[index] = number
            pseudo = source.raw + target.raw + struct.pack("!BBH", 0, 6, len(segment))
            segment = segment[:16] + struct.pack("!H", checksum(pseudo + segment)) + segment[18:]
            header = struct.pack("!BBHHHBBH", 0x45, 0, 20 + len(segment), identity, 0x4000, 64, 6, 0)
            header += source.raw + target.raw
            header = header[:10] + struct.pack("!H", checksum(header)) + header[12:]
            frame = target.mac + source.mac + b"\x08\x00" + header + segment
            stamp = round((self.start + time) * 1_000_000)
            data.append(struct.pack("<IIII", stamp // 1_000_000, stamp % 1_000_000, len(frame), len(frame)) + frame)
        return b"".join(data), frames


class Connection:
    """One TCP connection. The client is the side that opens it."""

    def __init__(self, capture, client, port, server, server_port):
        rng = capture.rng
        self.capture, self.hosts, self.ports = capture, (client, server), (port, server_port)
        self.sequence = [rng.getrandbits(32), rng.getrandbits(32)]
        self.identity = [rng.getrandbits(16), rng.getrandbits(16)]
        self.clock = [rng.getrandbits(31), rng.getrandbits(31)]
        self.echo = [0, 0]
        self.acknowledged = [0, 0]
        self.pending = None  # a delayed acknowledgement: (time, side)
        self.last = 0.0
        self.closed = False

    def packet(self, time, side, flags, payload=b"", first=False):
        other = 1 - side
        self.last = time = max(time, self.last + 0.00002)
        clock = (self.clock[side] + int(time * 1000)) % 2**32
        options = b"\x01\x01"
        if first:
            options = b"\x02\x04\x05\xb4\x04\x02"
        options += struct.pack("!BBII", 8, 10, clock, self.echo[side])
        if first:
            options += b"\x01\x03\x03\x07"
        segment = struct.pack("!HHIIBBHHH", self.ports[side], self.ports[other], self.sequence[side],
                              self.sequence[other] if flags & ACK else 0, (20 + len(options)) // 4 << 4, flags,
                              64240 if first else 501, 0, 0) + options + payload
        self.capture.add(time, self.hosts[side], self.hosts[other], (self.identity[side], segment))
        self.identity[side] = (self.identity[side] + 1) % 2**16
        self.sequence[side] = (self.sequence[side] + len(payload) + bool(flags & (SYN | FIN))) % 2**32
        self.echo[other] = clock
        return len(self.capture.packets) - 1

    def settle(self, time, side=None):
        """Sends a delayed acknowledgement, unless this side answers before it is due."""
        if self.pending and (self.pending[0] <= time or self.pending[1] != side):
            due, waiting = self.pending
            self.pending = None
            self.packet(min(due, time), waiting, ACK)
        elif self.pending:
            self.pending = None

    def open(self, time):
        self.packet(time, 0, SYN, first=True)
        self.packet(time + 0.00018, 1, SYN | ACK, first=True)
        self.packet(time + 0.00031, 0, ACK)
        return self.last

    def send(self, time, side, payload):
        """Returns the index of the last packet."""
        self.settle(time, side)
        index = None
        for offset in range(0, len(payload), 1448):
            part = payload[offset:offset + 1448]
            index = self.packet(time, side, ACK | (PSH if offset + 1448 >= len(payload) else 0), part)
        self.pending = (self.last + 0.04, 1 - side)
        return index

    def close(self, time, side):
        self.settle(time, side)
        self.packet(time, side, FIN | ACK)
        self.packet(self.last + 0.0004, 1 - side, FIN | ACK)
        self.packet(self.last + 0.0001, side, ACK)
        self.closed = True

    def reset(self, time, side):
        self.settle(time, side)
        self.packet(time, side, RST | ACK)
        self.closed = True


class Pool:
    """Connections that are used for one request at a time and closed when idle."""

    def __init__(self, capture, client, server, port, idle, greet=None):
        self.capture, self.client, self.server, self.port = capture, client, server, port
        self.idle, self.greet = idle, greet
        self.free, self.used = [], set()

    def expire(self, time):
        for connection in [c for c in self.free if c.idle_since + self.idle < time]:
            self.free.remove(connection)
            self.hang_up(connection, connection.idle_since + self.idle)

    def take(self, time):
        """Returns a connection and the time from which it is ready."""
        self.expire(time)
        if self.free:
            return self.free.pop(), time
        port = self.capture.rng.choice([p for p in range(32768, 60999) if p not in self.used])
        self.used.add(port)
        connection = Connection(self.capture, self.client, port, self.server, self.port)
        ready = connection.open(time)
        return connection, self.greet(connection, ready) if self.greet else ready

    def give(self, connection, time):
        connection.idle_since = time
        self.free.append(connection)

    def hang_up(self, connection, time):
        if self.greet:  # PostgreSQL clients say goodbye, idle HTTP connections are closed by the server
            connection.send(time, 0, message("X"))
            connection.pending = None
            connection.close(time + 0.0002, 0)
        else:
            connection.close(time, 1)


# --- PostgreSQL protocol -----------------------------------------------------

def message(kind, body=b""):
    return kind.encode() + struct.pack("!I", len(body) + 4) + body


def text(value):
    return value.encode() + b"\0"


def query(sql, values):
    bind = b"\0\0" + struct.pack("!HH", 0, len(values))
    for value in values:
        bind += struct.pack("!I", len(value)) + value.encode()
    return (message("P", b"\0" + text(sql) + b"\0\0") + message("B", bind + b"\0\x01\0\0") + message("D", b"P\0")
            + message("E", b"\0" + struct.pack("!I", 0)) + message("S"))


def result(columns, row, extended=True):
    """columns: (name, table, column number, type, length)"""
    data = message("1") + message("2") if extended else b""
    data += message("T", struct.pack("!H", len(columns)) + b"".join(
        text(name) + struct.pack("!IHIhih", table, number, kind, length, -1, 0)
        for name, table, number, kind, length in columns))
    if row:
        data += message("D", struct.pack("!H", len(row)) + b"".join(
            struct.pack("!I", len(value.encode())) + value.encode() for value in row))
    return data + message("C", text(f"SELECT {1 if row else 0}")) + message("Z", b"I")


def greet(connection, time):
    """Start of a PostgreSQL connection from a trusted address."""
    rng = connection.capture.rng
    body = struct.pack("!I", 196608) + b"".join(
        map(text, ["user", "weather", "database", "weather", "client_encoding", "UTF8"])) + b"\0"
    connection.send(time + 0.0005, 0, struct.pack("!I", len(body) + 4) + body)
    answer = message("R", struct.pack("!I", 0)) + b"".join(
        message("S", text(name) + text(value)) for name, value in PARAMETERS)
    answer += message("K", struct.pack("!II", rng.randint(200, 90000), rng.getrandbits(32))) + message("Z", b"I")
    connection.send(time + rng.uniform(0.002, 0.004), 1, answer)
    return connection.last + 0.0006


# --- Application -------------------------------------------------------------

def shown(tenths, quantity, imperial):
    """The value as the application formats it."""
    if imperial and quantity in ("temperature", "dew_point"):
        return f"{tenths * 0.18 + 32:.1f}"
    if imperial and quantity == "wind_speed":
        return f"{tenths * 0.223694:.1f}"
    return f"{int(tenths / 10)}.{abs(tenths) % 10}"  # loses the sign between -1 and 0


class Readings:
    """One value per station, quantity and minute, as tenths."""

    def __init__(self, rng, target, outlier):
        self.values = {}
        for station in range(len(STATIONS)):
            for quantity in QUANTITIES:
                low, high, step = {"temperature": (-95, 95, 6), "dew_point": (-130, 40, 6),
                                   "humidity": (420, 990, 12), "wind_speed": (3, 160, 9)}[quantity]
                value = rng.randint(low, high)
                for minute in range(-1, LENGTH // 60 + 1):
                    value = min(high, max(low, value + rng.randint(-step, step)))
                    if -9 <= value <= -1:
                        value = rng.choice([rng.randint(-16, -10), rng.randint(0, 6)])
                    self.values[station, quantity, minute] = value
        station, quantity, minute = target
        self.values[station, quantity, minute - 1] = rng.randint(1, 9)
        self.values[station, quantity, minute] = -rng.randint(1, 9)
        self.values[station, quantity, minute + 1] = rng.choice([rng.randint(-15, -10), rng.randint(0, 9)])
        self.values[outlier] = rng.randint(290, 480)  # unusual, but this is what the database says


class Service:
    """Handles requests in the order of time. Requests overlap."""

    def __init__(self, rng, capture, hosts, readings, ids):
        self.rng, self.capture, self.readings, self.ids = rng, capture, readings, ids
        self.gateway, self.app, self.database = hosts
        self.http = Pool(capture, self.gateway, self.app, 3000, 5)
        self.sql = Pool(capture, self.app, self.database, 5432, 10, greet)
        self.events, self.count = [], 0
        self.target = self.reset = None
        self.tables = rng.randint(16390, 16420), rng.randint(16421, 16460)

    def at(self, time, action, *values):
        self.count += 1
        heapq.heappush(self.events, (time, self.count, action, values))

    def run(self):
        while self.events:
            time, _, action, values = heapq.heappop(self.events)
            action(time, *values)
        for pool in (self.http, self.sql):  # connections that are still open when the recording ends
            for connection in pool.free:
                connection.settle(LENGTH + 1)

    def request(self, time, job):
        connection, ready = self.http.take(time)
        job["http"], job["id"] = connection, f"{self.rng.getrandbits(128):032x}"
        connection.send(ready + 0.0002, 0, (
            f"GET {job['path']} HTTP/1.1\r\nX-Request-ID: {job['id']}\r\nX-Forwarded-For: {job['client']}\r\n"
            f"Host: {self.app.address}:3000\r\nUser-Agent: {job['agent']}\r\nAccept: application/json\r\n\r\n").encode())
        if job.get("fault") == "gateway":
            self.at(connection.last + 0.004, self.break_http, job, 0)
        self.at(connection.last + self.rng.uniform(0.0006, 0.0015), self.lookup, job)

    def ask(self, time, sql, values, answer, duration):
        connection, ready = self.sql.take(time)
        index = connection.send(ready, 0, query(sql, values) if values else message("Q", text(sql)))
        connection.send(connection.last + duration, 1, answer)
        self.at(connection.last + 0.0001, lambda now: self.sql.give(connection, now))
        return index, connection.last

    def lookup(self, time, job):
        if job["path"] == "/healthz":
            _, done = self.ask(time, "SELECT 1", [], result([("?column?", 0, 0, 23, 4)], ["1"], False), 0.0003)
            return self.at(done + 0.0006, self.respond, job, 200, "ok")
        station = job["station"]
        known = station in STATIONS
        number = str(self.ids[station]) if known else ""
        row = [number, station.replace("-", " ").title()] if known else None
        columns = [("id", self.tables[0], 1, 23, 4), ("name", self.tables[0], 3, 25, -1)]
        _, done = self.ask(time, LOOKUP, [station], result(columns, row),
                           job.get("delay") or self.rng.choice([0.0004, 0.0009, 0.0016, 0.007, 0.009]) *
                           self.rng.uniform(0.8, 1.2))
        if known:
            self.at(done + self.rng.uniform(0.0004, 0.0009), self.reading, job)
        else:
            self.at(done + 0.0008, self.respond, job, 404, {"error": "unknown station"})

    def reading(self, time, job):
        quantity, minute = job["quantity"], int(time // 60)
        values = [str(self.ids[job["station"]]), quantity]
        if job.get("fault") in ("database", "client"):
            connection, ready = self.sql.take(time)
            connection.send(ready, 0, query(READING, values))
            side = 1 if job["fault"] == "database" else 0
            delay = self.rng.uniform(0.05, 0.3) if side else 5.0
            connection.reset(connection.last + delay, side)
            self.reset = connection, side
            return self.at(connection.last + 0.001, self.respond, job, 500, {"error": "database not available"})
        tenths = self.readings.values[STATIONS.index(job["station"]), quantity, minute]
        taken = self.capture.start + minute * 60
        stamp = datetime.fromtimestamp(taken, timezone.utc)
        columns = [("tenths", self.tables[1], 3, 23, 4), ("taken_at", self.tables[1], 4, 1184, 8)]
        index, done = self.ask(time, READING, values, result(columns, [str(tenths), f"{stamp:%Y-%m-%d %H:%M:%S}+00"]),
                               self.rng.uniform(0.0006, 0.003))
        imperial = "units=imperial" in job["path"]
        value = shown(tenths, quantity, imperial)
        if job.get("target"):
            self.target = job["id"], index, str(tenths), value
        self.at(done + (0.006 if job.get("target") else self.rng.uniform(0.0008, 0.004)), self.respond, job, 200, {
            "station": job["station"], "quantity": quantity, "value": value, "unit": UNITS[quantity][imperial],
            "observed_at": f"{stamp:%Y-%m-%dT%H:%M:%S}.000Z"})

    def respond(self, time, job, status, content):
        connection = job["http"]
        if connection.closed:
            return
        if job.get("fault") == "app":
            return self.break_http(time, job, 1)
        plain = isinstance(content, str)
        body = (content if plain else json.dumps(content, separators=(",", ":"))).encode()
        digest = base64.b64encode(hashlib.sha1(body).digest()).decode()[:27]
        now = datetime.fromtimestamp(self.capture.start + time, timezone.utc)
        reason = {200: "OK", 404: "Not Found", 500: "Internal Server Error"}[status]
        head = (f"HTTP/1.1 {status} {reason}\r\nX-Powered-By: Express\r\n"
                f"Content-Type: {'text/plain' if plain else 'application/json'}; charset=utf-8\r\n"
                f"Content-Length: {len(body)}\r\nETag: W/\"{len(body):x}-{digest}\"\r\n"
                f"Date: {now:%a, %d %b %Y %H:%M:%S} GMT\r\nConnection: keep-alive\r\nKeep-Alive: timeout=5\r\n\r\n")
        connection.send(time, 1, head.encode() + body)
        self.at(connection.last + 0.0003, lambda now: self.http.give(connection, now))

    def break_http(self, time, job, side):
        job["http"].reset(time, side)
        self.reset = job["http"], side

    def refuse(self, time):
        """Nobody listens on the port that an old check still tries."""
        port = self.rng.choice([p for p in range(32768, 60999) if p not in self.http.used])
        self.http.used.add(port)
        connection = Connection(self.capture, self.gateway, port, self.app, 9100)
        connection.packet(time, 0, SYN, first=True)
        segment = struct.pack("!HHIIBBHHH", 9100, port, 0, connection.sequence[0], 5 << 4, RST | ACK, 0, 0, 0)
        self.capture.add(time + 0.00012, self.app, self.gateway, (0, segment))


AGENTS = ["HarbourBoard/3.2", "TideWidget/1.8 (Android 15)", "TideWidget/1.8 (iOS 18.6)", "FerryDesk/5.0",
          "Mozilla/5.0 (X11; Linux x86_64; rv:143.0) Gecko/20100101 Firefox/143.0"]


def create(seed):
    """Returns (files, answers)."""
    rng = random.Random(f"wiretap:{seed}")
    start = datetime(2026, rng.choice([1, 2, 3, 11, 12]), rng.randint(1, 28), rng.randint(5, 20),
                     rng.choice(range(0, 60, 5)), tzinfo=timezone.utc)
    subnet = f"10.{rng.randint(10, 99)}.{rng.randint(1, 250)}"
    hosts = [Host(f"{subnet}.{number}", b"\x02" + rng.randbytes(5)) for number in rng.sample(range(10, 250), 3)]
    capture = Capture(rng, start.timestamp())

    # The wrong value, an unusual but correct value and a broken connection
    target = rng.randrange(len(STATIONS)), rng.choice(["temperature", "dew_point"]), rng.randint(2, 8)
    other = rng.choice([index for index in range(len(STATIONS)) if index != target[0]])
    outlier = other, "temperature", rng.choice([m for m in range(1, 9) if m != target[2]])
    broken = rng.choice([m for m in range(1, 9) if m not in (target[2], outlier[2])])
    fault = rng.choice(["gateway", "app", "database", "client"])

    readings = Readings(rng, target, outlier)
    numbers = rng.sample(range(11, 99), len(STATIONS))
    service = Service(rng, capture, hosts, readings, dict(zip(STATIONS, numbers)))
    clients = [f"{net}.{rng.randint(1, 254)}" for net in ("192.0.2", "198.51.100", "203.0.113") for _ in range(25)]

    def job(station, quantity, imperial=False, **extra):
        path = f"/v1/stations/{station}/current?quantity={quantity}" + ("&units=imperial" if imperial else "")
        return {"path": path, "station": station, "quantity": quantity, "client": rng.choice(clients),
                "agent": rng.choice(AGENTS), **extra}

    def burst(second, first=None, size=None):
        """A dashboard asks for several values at once, each of them only once."""
        minute = int(second // 60)
        pairs = [(station, quantity) for station in range(len(STATIONS)) for quantity in QUANTITIES
                 if (station, quantity, minute) != target]
        jobs = [job(STATIONS[station], quantity, rng.random() < 0.25)
                for station, quantity in rng.sample(pairs, size or rng.randint(1, 8))]
        if first:
            jobs.insert(rng.randint(2, 4), first)
        client, agent = rng.choice(clients), rng.choice(AGENTS)
        for entry in jobs:
            entry["client"], entry["agent"] = client, agent
            service.at(second, service.request, entry)
            second += rng.uniform(0.0001, 0.0007)

    second = 0.4
    while second < LENGTH - 8:
        if second % 60 < 59:  # no request spans two minutes
            burst(second)
        second += rng.uniform(0.3, 2.8)
    middle = rng.uniform(10, 50)
    burst(target[2] * 60 + middle, job(STATIONS[target[0]], target[1], target=True, delay=0.0045), 7)
    for _ in range(3):
        service.at(outlier[2] * 60 + rng.uniform(5, 55), service.request, job(STATIONS[other], "temperature"))
    service.at(broken * 60 + rng.uniform(5, 50), service.request,
               job(rng.choice(STATIONS), rng.choice(["humidity", "wind_speed"]), fault=fault))
    for second in range(rng.randint(1, 9), LENGTH - 8, 10):
        service.at(second + 0.2, service.request,
                   {"path": "/healthz", "client": hosts[0].address, "agent": "gateway-check/1.0"})
    for _ in range(14):
        service.at(rng.uniform(5, LENGTH - 10), service.request, job(rng.choice(["nort-quay", "harbor-mill", "test"]),
                                                                    "temperature"))
    for second in range(rng.randint(1, 50), LENGTH - 8, 60):
        service.at(second + rng.random(), service.refuse)
    service.run()

    data, frames = capture.write()
    request, index, stored, sent = service.target
    connection, side = service.reset
    return {"capture.pcap": data}, {
        "request": request,
        "query": str(frames[index]),
        "stored": stored,
        "shown": sent,
        "connection": f"{connection.hosts[0].address}:{connection.ports[0]}",
        "side": connection.hosts[side].address,
    }
