"""Creates the logs of seven services with wrong clocks, and the matching answers.

Everything happens in true time first. Each service then writes its log with
its own clock. verify() makes sure that the logs narrow down every answer.

The same seed always gives the same files and answers.
"""
import heapq
import json
import random
from datetime import datetime, timedelta, timezone

NAMES = ["aldmoor", "brackwater", "cinderhaven", "dunmouth", "eelstrand", "farrowby", "gullwick"]
ROLES = ["nginx", "apache", "haproxy", "json", "logfmt", "syslog", "postgres"]
APPS = ["json", "logfmt", "syslog"]
SOFTWARE = {"nginx": "nginx 1.28", "apache": "Apache 2.4", "haproxy": "HAProxy 3.2", "json": "portd (JSON)",
            "logfmt": "portd (logfmt)", "syslog": "portd (syslog)", "postgres": "PostgreSQL 17"}
STAMPED_AT_START = ("apache", "haproxy")
RESOLUTION = {"nginx": 1, "apache": 1, "syslog": 1, "haproxy": 0.001, "json": 0.001, "logfmt": 0.001,
              "postgres": 0.001}
WITH_ID = ("nginx", "json", "logfmt")
RELAY = "10.80.0.1"
HEADERS = 173  # HAProxy counts the response headers as well

LENGTH = 8 * 3600
TIMEOUT = 5.0
MAX_DRIFT = 0.0012
CALLS = 27500
RELEASES = 170
DECOYS = 9
QUIET_ZONE = 780  # seconds between the double release and a jump


class Clock:
    def __init__(self, offset=0.0, drift=0.0, jump_at=None, jump=0.0):
        self.offset, self.drift, self.jump_at, self.jump = offset, drift, jump_at, jump

    def error(self, time):
        jumped = self.jump_at is not None and time >= self.jump_at
        return self.offset + self.drift * time + (self.jump if jumped else 0)

    def read(self, time):
        return time + self.error(time)


class Fleet:
    """The seven services, their connections, clocks and log records."""

    def __init__(self, rng):
        self.rng = rng
        self.names = dict(zip(ROLES, rng.sample(NAMES, 7)))
        self.reference = rng.choice(ROLES[:-1])
        self.connect()
        self.set_clocks()
        self.records = []  # (role, direction, peer, method, path, status, size, start, end, id)
        self.pairs = []  # both records of calls that were answered
        # Every service has short times without traffic, like a clock that jumps forward
        self.lulls = {role: [(start, start + rng.uniform(70, 260)) for start in
                             (rng.uniform(900, LENGTH - 1200) for _ in range(3))] for role in ROLES}

    def connect(self):
        """Every service reaches all others. Several services write to the database."""
        rng, callers = self.rng, ROLES[:-1]
        while True:
            self.calls = {role: rng.sample([other for other in callers if other != role], rng.choice([2, 2, 3]))
                          for role in callers}
            incoming = [sum(role in targets for targets in self.calls.values()) for role in callers]
            if min(incoming) >= 1 and all(self.reach(role) == set(callers) for role in callers):
                break
        writers = [role for role in APPS if role != self.reference]
        for role in writers:
            self.calls[role].append("postgres")
        self.calls["postgres"] = []

    def reach(self, role):
        seen, todo = {role}, [role]
        while todo:
            for other in self.calls[todo.pop()]:
                if other not in seen:
                    seen.add(other)
                    todo.append(other)
        return seen

    def set_clocks(self):
        rng = self.rng
        others = [role for role in ROLES if role != self.reference]
        self.clocks = {role: Clock(rng.choice([-1, 1]) * rng.uniform(35, 210),
                                   rng.choice([-1, 1]) * rng.uniform(0.0003, MAX_DRIFT)) for role in others}
        self.clocks[self.reference] = Clock()
        first = rng.uniform(1.2, 4) * 3600
        second = rng.uniform(first + 4000, 7 * 3600)
        self.jumpers = rng.sample(others, 2)
        for role, time in zip(self.jumpers, (first, second)):
            clock = self.clocks[role]
            sign = 1 if clock.offset > 0 else -1
            clock.offset = sign * rng.uniform(130, 300)
            clock.jump_at = time
            clock.jump = -sign * (rng.randint(7, 24) * 10 + rng.uniform(-2, 2))

    def quiet(self, start, end, *roles):
        return any(start - 1 < stop and begin < end + 1 for role in roles for begin, stop in self.lulls[role])

    def record(self, role, direction, peer, method, path, status, size, start, end, identity):
        self.records.append((role, direction, peer, method, path, status, size, start, end, identity))
        return self.records[-1]

    def identity(self):
        return f"{self.rng.getrandbits(64):016x}"

    def serve(self, role, method, path, size, start, identity=None):
        """A request arrives at a service. Returns the record."""
        rng = self.rng
        duration = rng.uniform(0.001, 0.03) if role == "postgres" else rng.uniform(0.01, 0.25)
        status = 202 if method == "POST" else 200
        return self.record(role, "in", None, method, path, status, size, start, start + duration,
                           identity or self.identity())

    def call(self, source, target, method, path, start, failures=()):
        """Sends a request and repeats it at the given times as long as no answer arrives.

        Returns the time at which the request first reached the target.
        """
        rng = self.rng
        identity = self.identity()
        known = identity if source in WITH_ID and target in WITH_ID else None
        if target == "postgres":
            method = "SQL"
        size = rng.randint(180, 9400)
        arrival = None
        for lost, time in [(True, start), *((True, t) for t in failures[:-1]), (False, failures[-1])] \
                if failures else [(False, start)]:
            there = time + rng.uniform(0.004, 0.06)
            arrival = arrival or there
            served = self.serve(target, method, path, size, there, known)
            if lost:
                self.record(source, "out", target, method, path, None, 0, time, time + TIMEOUT, identity)
            else:
                back = served[8] + rng.uniform(0.004, 0.06)
                sent = self.record(source, "out", target, method, path, served[5], size, time, back, identity)
                if not path.startswith("INSERT"):  # nobody can tell from whom the database got these
                    self.pairs.append((sent, served))
        return arrival

    # --- Traffic ---

    def spread(self, origin, delays):
        """Times at which a release reaches the services, if every call is delayed like this."""
        reached, queue = {}, [(0.0, origin)]
        while queue:
            time, role = heapq.heappop(queue)
            if role not in reached:
                reached[role] = time
                for other in self.calls[role]:
                    heapq.heappush(queue, (time + delays[role, other], other))
        return reached

    def delays(self):
        return {(role, other): self.rng.uniform(3, 28) for role in ROLES for other in self.calls[role]}

    def release(self, container, start, origin, delays, late=None):
        """Every service passes a release on to the services it calls. Returns the arrival times."""
        rng = self.rng
        path, statement = f"/releases/{container}", f"INSERT INTO releases (container) VALUES ('{container}')"
        self.serve(origin, "POST", path, rng.randint(180, 9400), start)
        reached, queue = {}, [(start, 0, origin)]
        while queue:
            time, _, role = heapq.heappop(queue)
            if role in reached:
                continue
            reached[role] = time
            for other in self.calls[role]:
                begin, failures = time + delays[role, other], ()
                if late and rng.random() < 0.93:
                    failures = [begin + late + rng.uniform(0, 45)]
                    if rng.random() < 0.3:
                        failures.append(failures[0] + rng.uniform(7, 40))
                elif rng.random() < 0.04:
                    failures = [begin + TIMEOUT + rng.uniform(1, 3)]
                arrival = self.call(role, other, "POST", statement if other == "postgres" else path, begin, failures)
                heapq.heappush(queue, (arrival, len(self.records), other))
        return reached

    def chatter(self):
        """One ordinary call between two services, or a request from outside."""
        rng = self.rng
        start = rng.uniform(5, LENGTH - 30)
        method, path = rng.choice([
            ("GET", f"/berths/{rng.randint(1, 60)}"), ("GET", f"/tides?day={rng.randint(1, 28)}"),
            ("GET", f"/containers?page={rng.randint(1, 40)}"), ("PUT", f"/positions/{rng.randint(100, 180)}"),
            ("POST", "/messages"), ("GET", f"/cranes/{rng.randint(1, 25)}")])
        if rng.random() < 0.06:
            role = rng.choice(ROLES[:-1])
            if not self.quiet(start, start + 1, role):
                self.serve(role, method, path, rng.randint(180, 9400), start)
            return
        source, target = rng.choice([(role, other) for role in ROLES for other in self.calls[role]])
        if target == "postgres":
            number = rng.randint(1000, 99999)
            path = rng.choice([f"SELECT state, updated_at FROM berths WHERE visit = {number}",
                               f"UPDATE positions SET seen = now() WHERE ship = {number}",
                               f"SELECT container FROM manifests WHERE visit = {number} ORDER BY container"])
        failures = [start + TIMEOUT + rng.uniform(1, 3)] if rng.random() < 0.03 else ()
        if not self.quiet(start, start + 20, source, target):
            self.call(source, target, method, path, start, failures)


# --- Log formats -------------------------------------------------------------

def write_line(fleet, record, start_of_day, process):
    role, direction, peer, method, path, status, size, start, end, identity = record
    clock, name = fleet.clocks[role], fleet.names[role]
    time = start_of_day + timedelta(seconds=clock.read(start if role in STAMPED_AT_START else end))
    target = fleet.names.get(peer)
    incoming, duration = direction == "in", end - start
    clf, milli = f"{time:%d/%b/%Y:%H:%M:%S}", f"{time.microsecond // 1000:03d}"
    request = f'"{method} {path} HTTP/1.1"'
    client = RELAY if incoming else "127.0.0.1"

    if role == "nginx":
        line = (f'{client} - - [{clf} +0000] {request} {status or 504} {size if status else 167} "-" "portd/2.4" '
                f"host={name if incoming else target}.ports.example rt={duration:.3f} rid={identity}")
    elif role == "apache":
        line = (f"{name if incoming else target}.ports.example:80 {client} - - [{clf} +0000] {request} "
                f'{status or 504} {size if status else 247} "-" "portd/2.4" {round(duration * 1_000_000)}')
    elif role == "haproxy":
        answer = round(duration * 1000)
        route = "inbound local/portd" if incoming else f"outbound {target}/{target}"
        timers, state = (f"0/0/1/{answer - 2}/{answer}", "----") if status else (f"0/0/1/-1/{answer}", "sH--")
        line = (f"{client}:{32768 + int(identity[:4], 16) % 28000} [{clf}.{milli}] {route} {timers} {status or 504} "
                f"{size + HEADERS if status else 198} - - {state} 2/2/0/0/0 0/0 {request}")
    elif role == "json":
        entry = {"ts": f"{time:%Y-%m-%dT%H:%M:%S}.{milli}Z", "level": "info" if status else "warn",
                 "msg": "request served" if incoming else "call completed" if status else "call failed"}
        if target:
            entry["target"] = target
        entry |= {"statement": path} if method == "SQL" else {"method": method, "path": path}
        if not status:
            entry["error"] = "timeout"
        elif method != "SQL":
            entry |= {"status": status, "bytes": size}
        line = json.dumps(entry | {"ms": round(duration * 1000), "request_id": identity})
    elif role == "logfmt":
        what = f'statement="{path}"' if method == "SQL" else f"method={method} path={path}"
        result = "error=timeout" if not status else "" if method == "SQL" else f"status={status} bytes={size}"
        line = " ".join(filter(None, [
            f"ts={time:%Y-%m-%dT%H:%M:%S}.{milli}Z level={'info' if status else 'warn'}",
            "component=server" if incoming else f"component=client peer={target}",
            what, result, f"dur={round(duration * 1000)}ms request_id={identity}"]))
    elif role == "syslog":
        what = f'"{path}"' if method == "SQL" else f"{method} {path}"
        answer = "" if method == "SQL" else f" {status} {size} bytes"
        if incoming:
            text = f"served {what}{answer} in {duration:.3f} s"
        elif status:
            text = f"sent {what} to {target}{':' if answer else ''}{answer} in {duration:.3f} s"
        else:
            text = f"sent {what} to {target}: no answer after {duration:.3f} s"
        line = f"{time:%b} {time.day:2d} {time:%H:%M:%S} {name} portd[{process}]: {text}"
    else:
        line = (f"{time:%Y-%m-%d %H:%M:%S}.{milli} UTC [{process + int(identity[:1], 16)}] portd@harbour LOG:  "
                f"duration: {duration * 1000:.3f} ms  statement: {path}")
    return time, start, line


def write_logs(fleet, day):
    process, logs = fleet.rng.randint(300, 900), {role: [] for role in ROLES}
    for record in fleet.records:
        logs[record[0]].append(write_line(fleet, record, day, process))
    files = {}
    for role, lines in logs.items():
        lines.sort(key=lambda line: (line[0].replace(microsecond=0) if RESOLUTION[role] == 1 else line[0], line[1]))
        files[f"{fleet.names[role]}.log"] = "".join(line + "\n" for _, _, line in lines)
    return files


def describe(fleet):
    """The file services.txt"""
    rows = [("Service", "Software", "Time in the log", "Calls")]
    for role in sorted(ROLES, key=fleet.names.get):
        rows.append((fleet.names[role], SOFTWARE[role], "start" if role in STAMPED_AT_START else "end",
                     ", ".join(sorted(fleet.names[other] for other in fleet.calls[role])) or "-"))
    table = "\n".join(f"{a:<13}{b:<18}{c:<17}{d}" for a, b, c, d in rows)
    return f"""{table}

Time
  "start" and "end" say whether a line has the time at which a request began or ended.
  Every service writes with its own clock, in UTC.
  The clock of {fleet.names[fleet.reference]} is the reference clock.
  The logs were exported separately, each sorted by its written time.

Calls
  Calls pass a relay, so receivers only see the address {RELAY}. Calls from 127.0.0.1 are outgoing.
  A call without an answer after {TIMEOUT:.0f} seconds is repeated, sometimes much later. It may have been
  handled all the same.
  The size in the log is the size of the body. HAProxy adds the headers, always {HEADERS} bytes.

Releases
  A container is released by one request from outside, to any service except the database. These
  requests are never repeated.
  A service that learns of a release passes it on once to every service it calls.
  Nothing in the logs tells two releases of the same container apart.
"""


# --- Verification ------------------------------------------------------------

def stamp(fleet, record):
    """Earliest and latest start and end of a request that its log line allows, by the clock of the service."""
    role, start, end = record[0], record[7], record[8]
    step, duration = RESOLUTION[role], end - start
    written = fleet.clocks[role].read(start if role in STAMPED_AT_START else end) // step * step
    low, high = written - 0.001, written + step + 0.001
    return (low, high, low + duration, high + duration) if role in STAMPED_AT_START else \
        (low - duration, high - duration, low, high)


def bounds(fleet, moment, side=None, window=600):
    """Limits for the error of every clock against the reference, from calls around a moment.

    The request cannot arrive before it was sent, and the answer cannot arrive
    before the request was handled. With side, only calls before (-1) or after
    (1) the moment count.
    """
    limits = {}
    for sent, served in fleet.pairs:
        distance = sent[7] - moment
        if abs(distance) > window or (side and distance * side < 6):
            continue
        slack = 2 * MAX_DRIFT * (abs(distance) + 1)
        a, b = stamp(fleet, sent), stamp(fleet, served)
        low, high = b[2] - a[3] - slack, b[1] - a[0] + slack
        edge = sent[0], served[0]
        old = limits.get(edge, (-1e9, 1e9))
        limits[edge] = max(old[0], low), min(old[1], high)
    known = {role: (-1e9, 1e9) for role in ROLES}
    known[fleet.reference] = (0.0, 0.0)
    for _ in ROLES:
        for (a, b), (low, high) in limits.items():
            known[b] = max(known[b][0], known[a][0] + low), min(known[b][1], known[a][1] + high)
            known[a] = max(known[a][0], known[b][0] - high), min(known[a][1], known[b][1] - low)
    return known


def nearest_ten(value):
    return round(value / 10) * 10


def verify(fleet, second):
    """True if the logs allow only one answer, and the written times suggest wrong ones."""
    moment = second["postgres"]
    known = bounds(fleet, moment)
    order = sorted(second, key=second.get)
    limits, written = {}, {}
    for role in ROLES:
        written[role] = fleet.clocks[role].read(second[role])
        slack = RESOLUTION[role] + 0.3 + MAX_DRIFT * abs(second[role] - moment)
        limits[role] = written[role] - known[role][1] - slack, written[role] - known[role][0] + slack
    if any(limits[a][1] + 1 > limits[b][0] for a, b in zip(order, order[1:])):
        return False
    if nearest_ten(limits["postgres"][0] - 0.5) != nearest_ten(limits["postgres"][1] + 0.5):
        return False
    for role in fleet.jumpers:
        clock = fleet.clocks[role]
        before, after = bounds(fleet, clock.jump_at, -1), bounds(fleet, clock.jump_at, 1)
        low, high = after[role][0] - before[role][1], after[role][1] - before[role][0]
        if nearest_ten(low - 0.5) != nearest_ten(high + 0.5):
            return False

    tempting = sorted(written, key=written.get)
    return (tempting[0] not in (order[0], "postgres") and tempting != order
            and abs(written["postgres"] - moment) > 20)


def attempt(rng, day):
    fleet = Fleet(rng)
    jumps = [fleet.clocks[role].jump_at for role in fleet.jumpers]

    def moment(length, low=300, high=LENGTH - 1500):
        """A random time without a lull for this long."""
        while True:
            time = rng.uniform(low, high)
            if not fleet.quiet(time, time + length, *ROLES):
                return time

    containers = [f"{owner}U{number:07d}" for owner in rng.sample(["QRS", "VEX", "HJK", "TZO", "WYN"], 4)
                  for number in rng.sample(range(1000000, 9999999), (RELEASES + 3) // 4)]
    rng.shuffle(containers)
    twice, late, others = containers[0], containers[1:1 + DECOYS], containers[1 + DECOYS:]

    # The container that is released twice
    callers = ROLES[:-1]
    for _ in range(3000):
        gap, start = rng.uniform(560, 1100), moment(200, 2400, LENGTH - 2400)
        begin = start + gap
        if (not fleet.quiet(begin - 10, begin + 200, *ROLES)
                and all(abs(time - jump) > QUIET_ZONE for time in (start, begin) for jump in jumps)):
            break
    else:
        return None
    origin = rng.choice(callers)
    for _ in range(3000):
        delays = fleet.delays()
        times = sorted(fleet.spread(origin, delays).values())
        if min(b - a for a, b in zip(times, times[1:])) > 5:
            break
    else:
        return None
    arrival = begin + fleet.spread(origin, delays)["postgres"]
    begin += nearest_ten(arrival) - arrival + rng.uniform(-1, 1)
    fleet.release(twice, start, rng.choice(callers), fleet.delays())
    second = fleet.release(twice, begin, origin, delays)

    for container in late:
        while True:
            time, delay = moment(220), rng.uniform(560, 1100)
            if not fleet.quiet(time + delay, time + delay + 320, *ROLES):
                break
        fleet.release(container, time, rng.choice(callers), fleet.delays(), late=delay)
    for container in others:
        fleet.release(container, moment(220), rng.choice(callers), fleet.delays())
    for _ in range(CALLS):
        fleet.chatter()

    handled = {container: sum(record[1] == "in" and container in record[4] for record in fleet.records)
               for container in (twice, *late)}
    if max(handled, key=handled.get) == twice or not verify(fleet, second):
        return None
    clock = fleet.clocks[fleet.jumpers[0]]
    answers = {
        "container": twice,
        "origin": fleet.names[origin],
        "time": f"{day + timedelta(seconds=nearest_ten(second['postgres'])):%H:%M:%S}",
        "clock": fleet.names[fleet.jumpers[0]],
        "jump": str(nearest_ten(clock.jump)),
        "order": ", ".join(fleet.names[role] for role in sorted(second, key=second.get)),
    }
    return {"services.txt": describe(fleet), **write_logs(fleet, day)}, answers


def create(seed):
    """Returns (files, answers)."""
    rng = random.Random(f"dead-reckoning:{seed}")
    day = datetime(2026, rng.randint(1, 12), rng.randint(1, 28), rng.randint(2, 12), tzinfo=timezone.utc)
    while True:
        result = attempt(rng, day)
        if result:
            return result
