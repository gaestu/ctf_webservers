"""Creates the logs of one auction evening and the matching answers from a seed.

The same seed always gives the same files and answers. The clocks of the proxy
and the database agree, the clock of the application is some seconds off.
"""
import json
import random
from bisect import bisect_left, insort
from datetime import datetime, timedelta, timezone

LENGTH = 3 * 3600
APP_HOST, PROXY_HOST = "10.60.0.5", "10.60.0.2"
PREFIX = "saleroom@auction"
LOCAL = timezone(timedelta(hours=2))  # summer time at the auction house

BROWSERS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:143.0) Gecko/20100101 Firefox/143.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.6 Safari/605.1.15",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.6 Mobile/15E148 Safari/604.1",
]
TABLET = "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36"
FIRST = ["anna", "boris", "carla", "david", "elena", "felix", "gina", "hugo", "irene", "jakob", "karin", "luis",
         "marta", "nils", "olga", "paul", "rosa", "simon", "tilda", "viktor"]
LAST = ["adler", "brandt", "castell", "dorn", "ebner", "falk", "gerber", "holm", "iversen", "jansen", "keller",
        "lorenz", "moser", "nolte", "orlov", "pohl", "richter", "sander", "thoma", "weiss"]

MAX_BID = "SELECT max(amount) FROM bids WHERE lot_id = $1"
INSERT_BID = "INSERT INTO bids (lot_id, paddle, amount) VALUES ($1, $2, $3)"


class Pool:
    """Database connections of the application. Each serves one request at a time and is replaced after a while."""

    def __init__(self, rng, incident):
        self.connections, pid = [], rng.randint(2100, 2900)
        ports = iter(rng.sample(range(33000, 60000), 200))
        begins = []
        for slot in range(4):
            while True:
                times = [rng.uniform(-1500, -60)]
                while times[-1] < LENGTH:
                    times.append(times[-1] + rng.uniform(1300, 1900))
                # The same connection is in use before, during and after the incident.
                if not any(abs(time - incident) < 200 for time in times):
                    break
            begins += [(begin, end - 0.2, slot) for begin, end in zip(times, times[1:])]
        for begin, end, slot in sorted(begins):
            pid += rng.randint(1, 40)
            self.connections.append({"begin": begin, "end": end, "slot": slot, "pid": pid, "port": next(ports),
                                     "busy": []})

    def at(self, time, slot):
        return next(c for c in self.connections if c["slot"] == slot and c["begin"] < time < c["end"])

    def reserve(self, connection, begin, end):
        """Returns whether the connection is free from begin to end, and marks it as used."""
        if not connection["begin"] + 1 < begin < end < connection["end"] - 1:
            return False
        busy = connection["busy"]
        index = bisect_left(busy, (begin, end))
        if index and busy[index - 1][1] + 0.05 > begin or index < len(busy) and busy[index][0] - 0.05 < end:
            return False
        insort(busy, (begin, end))
        return True


class Evening:
    def __init__(self, rng):
        self.rng = rng
        self.start = datetime(2026, rng.randint(5, 9), rng.randint(1, 28), 16, 30, tzinfo=timezone.utc)
        # Early enough in its second for another bid on the same connection in the same second.
        self.incident = rng.randint(5400, 8400) + rng.uniform(0.35, 0.55)
        self.offset = rng.choice([-1, 1]) * rng.choice([n for n in range(13, 98) if n != 60])
        self.pool = Pool(rng, self.incident)
        self.requests = []

    def add(self, time, session, method, path, *, status=200, size=None, statements=(), slot=None, login=None):
        """Adds one request. statements are (sql, parameters, pause in seconds before it)."""
        rng, connection = self.rng, None
        duration = rng.uniform(0.004, 0.012)
        if statements:
            duration += sum(pause for *_, pause in statements)
            free = [c for c in self.pool.connections if slot in (None, c["slot"])]
            rng.shuffle(free)
            connection = next((c for c in free if self.pool.reserve(c, time, time + duration)), None)
            if connection is None:
                return None
        request = {"time": time, "end": time + duration, "session": session, "method": method, "path": path,
                   "status": status, "size": size or rng.randint(300, 9000), "statements": statements,
                   "connection": connection, "login": login, "id": f"{rng.getrandbits(128):032x}"}
        self.requests.append(request)
        return request

    def stamp(self, second):
        return self.start + timedelta(milliseconds=int(second * 1000))


def address(session, time):
    """Devices change their network from time to time."""
    return [value for begin, value in session["addresses"] if begin <= time][-1]


def query(rng, sql, *parameters):
    return sql, parameters, rng.uniform(0.002, 0.007)


def office_change(rng, lots, paddles):
    """Returns (statement, changed record) for a change that the office makes."""
    table = rng.choice(["reserve", "closing", "credit", "absentee", "sellers"])
    lot, paddle, number = rng.choice(lots), rng.choice(paddles), rng.randint(1000, 1999)
    return {
        "reserve": (query(rng, "UPDATE lots SET reserve_price = $1 WHERE id = $2", f"{rng.randint(4, 90) * 50}.00", lot),
                    f"lots:{lot}"),
        "closing": (query(rng, "UPDATE lots SET estimate = $1 WHERE id = $2", f"{rng.randint(8, 99) * 50}.00", lot),
                    f"lots:{lot}"),
        "credit": (query(rng, "UPDATE paddles SET credit_limit = $1 WHERE number = $2", f"{rng.randint(2, 60) * 500}.00",
                         paddle), f"paddles:{paddle}"),
        "absentee": (query(rng, "DELETE FROM absentee_bids WHERE id = $1", number), f"absentee_bids:{number}"),
        "sellers": (query(rng, "UPDATE sellers SET commission = $1 WHERE id = $2", f"{rng.randint(20, 60) / 200:.3f}",
                          number), f"sellers:{number}"),
    }[table]


def create_sessions(evening, accounts, staff):
    """Every session has periods (begin, end, account) and addresses (begin, address)."""
    rng = evening.rng
    addresses = [f"{net}.{host}" for net in ("192.0.2", "198.51.100", "203.0.113") for host in range(1, 255)]
    rng.shuffle(addresses)
    session_id = lambda: f"{rng.getrandbits(48):012x}"
    sessions = [{"id": session_id(), "agent": rng.choice(BROWSERS), "addresses": [(-9999, addresses.pop())],
                 "periods": [(rng.uniform(5, 2400), LENGTH, name)], "office": False} for name in accounts[:45]]
    for name in staff[:2]:
        sessions.append({"id": session_id(), "agent": BROWSERS[1], "addresses": [(-9999, addresses.pop())],
                         "periods": [(rng.uniform(5, 300), LENGTH, name)], "office": True})
    # Tablets in the saleroom are passed on, and the browser keeps its session.
    house, shared = addresses.pop(), accounts[45:] + staff[2:]
    rng.shuffle(shared)
    for index in range(4):
        periods, time = [], rng.uniform(5, 300)
        names = shared[index::4]
        while time < LENGTH:
            end = time + rng.uniform(500, 1300)
            periods.append((time, min(end, LENGTH), names[len(periods) % len(names)]))
            time = end + rng.uniform(15, 60)
        networks, time = [(-9999, house)], 0
        while (time := time + rng.uniform(400, 1500)) < LENGTH:
            networks.append((time, addresses.pop() if networks[-1][1] == house else house))
        sessions.append({"id": session_id(), "agent": TABLET, "addresses": networks, "periods": periods,
                         "office": False})
    return sessions, addresses


def place_incident(evening, sessions, addresses, lot, amount, paddles):
    """Adds the disputed bid and everything that has to happen close to it."""
    rng, time = evening.rng, evening.incident
    tablet = sessions[-1]
    # The tablet changed its network between the login and the bid, and its user afterwards.
    begin, end = time - rng.uniform(200, 700), time + rng.uniform(100, 500)
    before, after = begin - rng.uniform(15, 60), end + rng.uniform(15, 60)
    others = tablet["periods"]
    names = list(dict.fromkeys(name for *_, name in others))
    account, previous, following = names[0], names[1], names[2]
    tablet["periods"] = ([period for period in others if period[1] < before - 400]
                         + [(before - 380, before, previous), (begin, end, account), (after, after + 600, following)]
                         + [period for period in others if period[0] > after + 620])
    first, second = addresses.pop(), addresses.pop()
    tablet["addresses"] = [(-9999, first), (time - rng.uniform(60, 180), second), (time + rng.uniform(40, 90), first)]

    bidder = iter(rng.sample(sessions[:45], 6))
    slot, early, late, third = rng.sample(range(4), 4)
    own, rival, latecomer = paddles[-1], *rng.sample(paddles[:-1], 2)
    change, record = office_change(rng, [n for n in range(1, 200) if n != lot], paddles)

    def bid(at, session, slot, lot, paddle, amount, *extra, status=201):
        statements = [("BEGIN", (), 0.003), (MAX_BID, (lot,), 0.003), (INSERT_BID, (lot, paddle, amount), 0.004),
                      *extra]
        request = evening.add(at, session, "POST", "/api/bids", status=status, size=rng.randint(61, 88),
                              statements=statements, slot=slot)
        assert request, "the connection is in use"
        return request

    commit = ("COMMIT", (), 0.004)
    disputed = bid(time, tablet, slot, lot, own, amount, change, commit)
    *head, _, _ = disputed["statements"]
    insert_at = time + sum(pause for *_, pause in head)
    # The same bid was taken back by the application before, and refused by the database afterwards.
    bid(time - rng.uniform(0.1, 0.3), next(bidder), early, lot, rival, amount,
        query(rng, "SELECT credit_limit FROM paddles WHERE number = $1", rival), ("ROLLBACK", (), 0.003), status=409)
    # The database lets it wait until the disputed bid is complete.
    bid(insert_at - 0.008, next(bidder), late, lot, latecomer, amount,
        ("ERROR", (lot, amount), change[2] + commit[2]), ("ROLLBACK", (), 0.002), status=409)
    # Bids in the same second, one of them on the same connection. The last bid uses this connection at the moment
    # that the clock of the application seems to point to.
    for at, where in ((time + 0.3, slot), (time + 0.2, third), (time - 0.25, third), (time - evening.offset, slot)):
        other = rng.choice([n for n in range(1, 200) if n != lot])
        bid(at, next(bidder), where, other, rng.choice(paddles), f"{rng.randint(4, 200) * 50}.00", commit)
    # The same connection changes another record directly before.
    other = record
    while other == record:
        statement, other = office_change(rng, [n for n in range(1, 200) if n != lot], paddles)
    office = [session for session in sessions if session["office"]]
    assert evening.add(time - 0.3, rng.choice(office), "POST", "/api/office/changes", status=204, size=1, slot=slot,
                       statements=[("BEGIN", (), 0.003), statement, commit]), "the connection is in use"
    return disputed, account, record


def add_visitors(evening, sessions, live_lot, disputed, paddle_of, paddles):
    rng, prices, taken = evening.rng, {}, {disputed}
    begin, commit = ("BEGIN", (), 0.003), ("COMMIT", (), 0.004)
    select = lambda sql, *values: [begin, query(rng, sql, *values), commit]
    actions = []
    for session in sessions:
        for start, end, account in session["periods"]:
            evening.add(start, session, "POST", "/login", status=303, size=5, login=("login", account),
                        statements=select("SELECT password_hash FROM accounts WHERE name = $1", account))
            if end < LENGTH:
                evening.add(end, session, "POST", "/logout", status=303, size=5, login=("logout", account))
            time = start + 2
            while (time := time + rng.expovariate(1 / 45)) < end - 2:
                actions.append((time, session, account))
    actions.sort(key=lambda action: action[0])
    for time, session, account in actions:
        if time > evening.incident:
            prices[disputed[0]] = max(disputed[1], prices.get(disputed[0], 0))
        lot = live_lot(time) if rng.random() < 0.7 else rng.randint(1, 199)
        kind = rng.random()
        if session["office"] and kind < 0.4:
            evening.add(time, session, "POST", "/api/office/changes", status=204, size=1,
                        statements=[begin, office_change(rng, range(1, 200), paddles)[0], commit])
        elif kind < 0.35:
            evening.add(time, session, "GET", f"/lots/{lot}", size=rng.randint(5000, 9000),
                        statements=select("SELECT id, title, estimate, closes_at FROM lots WHERE id = $1", lot))
            assets = {"/static/site.css": 18423, "/static/site.js": 40211, f"/static/lots/{lot}.jpg": 31000 + lot * 977}
            for asset in rng.sample(list(assets), 2):
                evening.add(time + rng.uniform(0.1, 0.4), session, "GET", asset, size=assets[asset])
        elif kind < 0.6:
            evening.add(time, session, "GET", f"/api/lots/{lot}/price", size=rng.randint(40, 60),
                        statements=select(MAX_BID, lot))
        elif kind < 0.9:
            price = prices.get(lot, rng.randint(4, 120) * 50) + rng.choice([50, 100, 250])
            while (lot, price) in taken:
                price += 50
            extra, status = [commit], 201
            if rng.random() < 0.12:
                closes = evening.stamp(time + 120).strftime("%Y-%m-%d %H:%M:%S+00")
                extra = [query(rng, "UPDATE lots SET closes_at = $1 WHERE id = $2", closes, lot), commit]
            elif rng.random() < 0.06:
                extra = [query(rng, "SELECT credit_limit FROM paddles WHERE number = $1", paddle_of[account]),
                         ("ROLLBACK", (), 0.003)]
                status = 409
            if evening.add(time, session, "POST", "/api/bids", status=status, size=rng.randint(61, 88), statements=[
                    begin, query(rng, MAX_BID, lot), query(rng, INSERT_BID, lot, paddle_of[account], f"{price}.00"),
                    *extra]) and status == 201:
                prices[lot] = price
                taken.add((lot, price))
        elif kind < 0.95:
            evening.add(time, session, "POST", "/api/watchlist", status=201, size=rng.randint(30, 50), statements=select(
                "INSERT INTO watchlist (paddle, lot_id) VALUES ($1, $2)", paddle_of[account], lot))
        else:
            evening.add(time, session, "GET", "/catalogue", size=rng.randint(20000, 22000))


def write_proxy(evening):
    lines = []
    for request in sorted(evening.requests, key=lambda request: request["end"]):
        session, end = request["session"], request["end"] + 0.0008
        size = 0 if request["status"] == 204 else request["size"]
        lines.append(f'{address(session, request["time"])} - - [{evening.stamp(end).astimezone(LOCAL):%Y-%m-%dT%H:%M:%S}'
                     f'+02:00] "{request["method"]} {request["path"]} HTTP/2.0" {request["status"]} {size} "-" '
                     f'"{session["agent"]}" rt={end - request["time"]:.3f} id={request["id"]}\n')
    return "".join(lines)


def write_application(evening):
    entries = []

    def log(time, message, **values):
        stamp = evening.stamp(time + evening.offset)
        level = "warn" if values.get("status") == 409 else "info"
        entries.append((time, len(entries), json.dumps({
            "time": f"{stamp:%Y-%m-%dT%H:%M:%S}.{stamp.microsecond // 1000:03}Z", "level": level, "msg": message,
            **values}, separators=(",", ":")) + "\n"))

    for connection in evening.pool.connections:
        log(connection["begin"] + 0.011, "database connection opened", local_port=connection["port"])
        if connection["end"] < LENGTH:
            log(connection["end"], "database connection closed", local_port=connection["port"])
    for request in evening.requests:
        if request["path"].startswith("/static/"):
            continue
        session = request["session"]["id"]
        if request["login"]:
            action, account = request["login"]
            log(request["end"] - 0.0005, action, request_id=request["id"], session=session, account=account)
        values = {"request_id": request["id"], "session": session, "remote": PROXY_HOST, "method": request["method"],
                  "route": "/".join("{id}" if part.isdigit() else part for part in request["path"].split("/")),
                  "status": request["status"],
                  "duration_ms": int(request["end"] * 1000) - int(request["time"] * 1000)}
        if request["connection"]:
            values["db_port"] = request["connection"]["port"]
        log(request["end"], "request", **values)
    return "".join(line for time, _, line in sorted(entries) if time >= 0)


def write_database(evening):
    """Writes the log of PostgreSQL 17 with log_statement = all and the process and transaction ID in each line."""
    entries = []

    def log(time, pid, xid, level, text, user=PREFIX):
        entries.append((time, len(entries), pid, xid, f"{user} xid=", f"{level}:  {text}\n"))

    for connection in evening.pool.connections:
        begin, end, pid = connection["begin"], connection["end"], connection["pid"]
        where = f"host={APP_HOST} port={connection['port']}"
        log(begin, pid, None, "LOG", f"connection received: {where}", user="[unknown]@[unknown]")
        log(begin + 0.007, pid, None, "LOG", 'connection authenticated: identity="saleroom" method=scram-sha-256 '
                                             "(/var/lib/postgresql/data/pg_hba.conf:128)")
        log(begin + 0.007, pid, None, "LOG", "connection authorized: user=saleroom database=auction")
        if end < LENGTH:
            minutes, seconds = divmod(end - begin, 60)
            log(end, pid, None, "LOG", f"disconnection: session time: 0:{int(minutes):02}:{int(seconds * 1000) / 1000:06.3f} "
                                       f"user=saleroom database=auction {where}")
    for request in evening.requests:
        time, pid, key, insert = request["time"], (request["connection"] or {}).get("pid"), None, None
        for sql, values, pause in request["statements"]:
            time += pause
            if sql == "ERROR":
                # The transaction ID is assigned when the first change is made, after its statement was logged.
                lot, amount = values
                log(time, pid, key, "ERROR", 'duplicate key value violates unique constraint "bids_lot_id_amount_key"')
                log(time, pid, key, "DETAIL", f"Key (lot_id, amount)=({lot}, {amount}) already exists.")
                log(time, pid, key, "STATEMENT", insert)
                continue
            log(time, pid, key, "LOG", f"execute <unnamed>: {sql}" if values else f"statement: {sql}")
            if values:
                parameters = ", ".join(f"${index} = '{value}'" for index, value in enumerate(values, 1))
                log(time, pid, key, "DETAIL", f"Parameters: {parameters}")
            if key is None and sql.startswith(("INSERT", "UPDATE", "DELETE")):
                key, insert = (time, pid), sql

    numbers, lines = {}, []
    for number, key in enumerate(sorted({entry[3] for entry in entries if entry[3]}), 48213):
        numbers[key] = number
    for time, _, pid, key, prefix, text in sorted(entries, key=lambda entry: entry[:2]):
        if time >= 0:
            stamp = evening.stamp(time)
            lines.append(f"{stamp:%Y-%m-%d %H:%M:%S}.{stamp.microsecond // 1000:03} UTC [{pid}] "
                         f"{prefix}{numbers.get(key, 0)} {text}")
    return "".join(lines)


def create(seed):
    """Returns (files, answers)."""
    rng = random.Random(f"chain-of-custody:{seed}")
    evening = Evening(rng)
    names = rng.sample([f"{first}.{last}" for first in FIRST for last in LAST], 60)
    accounts, staff = names[:54], names[54:]
    paddles = rng.sample(range(100, 400), 61)  # nobody signs in with the last one
    paddle_of = dict(zip(names, paddles))
    sessions, addresses = create_sessions(evening, accounts, staff)

    order = rng.sample(range(1, 200), 60)
    live_lot = lambda time: order[int(time // 200) % len(order)]
    lot, amount = live_lot(evening.incident), rng.randint(300, 480) * 50
    disputed, account, record = place_incident(evening, sessions, addresses, lot, f"{amount}.00", paddles)
    add_visitors(evening, sessions, live_lot, (lot, amount), paddle_of, paddles)

    complaint = f"""Auction of {evening.start:%d %B %Y}

Lot {lot}, accepted bid of EUR {amount:,}.00

The owner of the paddle says that this bid is not his. He was not signed in at the time.
Nobody in the saleroom remembers it either. Please find out where it came from.
"""
    answers = {
        "request": disputed["id"],
        "account": account,
        "client": address(disputed["session"], disputed["time"]),
        "process": str(disputed["connection"]["pid"]),
        "record": record,
    }
    return {"complaint.txt": complaint, "proxy/access.log": write_proxy(evening),
            "application/app.log": write_application(evening),
            "database/postgresql.log": write_database(evening)}, answers
