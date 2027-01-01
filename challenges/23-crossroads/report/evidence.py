"""Creates the HAProxy log of a ticket shop, two configurations and the matching answers from a seed.

The log comes from a small simulation of visitors, servers and queues. Its format
follows HAProxy 3.0 with "option httplog". The same seed always gives the same files.
"""
import heapq
import random
from collections import deque
from datetime import datetime, timedelta, timezone

SECOND, MINUTE, HOUR, DAY = 1000, 60_000, 3_600_000, 86_400_000  # all times are in milliseconds
NAMES = ["aspen", "birch", "cedar", "maple", "rowan", "willow", "alder", "hazel"]
ASSETS = {"/static/shop.css": 21840, "/static/shop.js": 88210, "/static/hall.svg": 15322, "/static/plan.pdf": 2411090,
          "/static/season.jpg": 412877}
ORDER_SIZE = 4210
SERVER_LIMIT, CHECK_LIMIT = 30 * SECOND, 5 * SECOND


class Server:
    def __init__(self, backend, name, limit, errors=0.0):
        self.backend, self.name, self.limit = backend, name, limit
        self.errors = errors  # share of requests that the application itself answers with status 500
        self.active, self.served, self.up = 0, 0, True
        self.queue = deque()
        self.outages = []  # the failure that the questions are about
        self.restarts = []  # short times without any connection

    def within(self, periods, time):
        return any(start <= time < end for start, end in periods)


class Request:
    def __init__(self, visitor, method, path):
        self.visitor, self.method, self.path = visitor, method, path
        self.accepted = self.headers = self.waited = self.queued_at = self.position = 0
        self.server, self.cookie, self.retries = None, "--", "0"


class Balancer:
    """Simulates the load balancer and collects the lines of its log."""

    def __init__(self, rng, start, shop, files, state, change, limit, patience):
        self.rng, self.start, self.shop, self.files, self.state, self.change = rng, start, shop, files, state, change
        self.limit = limit  # connections per server after the change
        self.patience = patience  # timeout queue
        self.events, self.number, self.lines = [], 0, []
        self.open, self.turn, self.behind = 0, 0, {"bk_shop": 0, "bk_static": 0}
        self.pids = rng.sample(range(900, 30000), 2)

    def plan(self, time, action, *values):
        self.number += 1
        heapq.heappush(self.events, (time, self.number, action, values))

    def run(self):
        while self.events:
            time, _, action, values = heapq.heappop(self.events)
            action(time, *values)

    def note(self, time, text):
        moment = self.start + timedelta(milliseconds=time)
        pid = self.pids[time >= self.change]
        self.lines.append((time, f"{moment:%b %e %H:%M:%S} lb1 haproxy[{pid}]: {text}\n"))

    def next_server(self, other_than=None):
        while True:
            self.turn += 1
            server = self.shop[self.turn % len(self.shop)]
            if server.up and server is not other_than:
                return server

    def accept(self, time, request):
        rng, visitor = self.rng, request.visitor
        request.accepted = time
        request.headers = rng.choice([0, 0, 0, 0, 1, 1, 2, 4]) if rng.random() < 0.985 else rng.randint(200, 9500)
        self.open += 1
        static = request.path in ASSETS
        self.behind["bk_static" if static else "bk_shop"] += 1
        if static:
            request.server = self.files
        elif visitor["server"] is None:
            request.server, request.cookie = self.next_server(), "NI"
        elif not visitor["server"].up:
            request.server, request.cookie = self.next_server(), "DI"
        else:
            request.server, request.cookie = visitor["server"], "VN"
        if not static and request.server.within(request.server.restarts, time):
            # Connection refused: two pauses of a second, then another server.
            request.server = self.next_server(other_than=request.server)
            request.cookie = "NI" if request.cookie == "NI" else "DI"
            request.retries = "+3"
            request.waited = rng.randint(2001, 2005)
        self.plan(time + request.headers + request.waited, self.assign, request)

    def assign(self, time, request):
        server = request.server
        if server.active >= server.limit or server.queue:
            request.queued_at, request.position = time, server.served
            server.queue.append(request)
            self.plan(time + self.patience, self.give_up, request)
        else:
            self.connect(time, request, 0)

    def give_up(self, time, request):
        server = request.server
        if request in server.queue:
            server.queue.remove(request)
            waited, late = request.waited + time - request.queued_at, self.rng.randint(1, 4)
            self.plan(time + late, self.write, request, (waited + late, -1, -1), 503, 217, "sQ",
                      server.served - request.position + 1)

    def connect(self, time, request, position):
        rng, server = self.rng, request.server
        server.active += 1
        connect, state = rng.choice([0, 0, 0, 1, 1, 2]), "--"
        if server is self.files:
            reply, status, size = rng.randint(0, 9), 200, ASSETS[request.path]
            transfer = size // rng.randint(700, 9000)
            if rng.random() < 0.3:
                status, size, transfer = 304, 161, 0
            elif rng.random() < 0.1 * (size > 100000):
                size, transfer, state = rng.randint(20000, size - 1000), rng.randint(300, 9000), "CD"
        elif request.method == "POST" and server.within(server.outages, time):
            state, limit = self.state, SERVER_LIMIT + rng.randint(0, 4)
            delay = limit if state[0] == "s" else rng.randint(12 * SECOND, 24 * SECOND)
            if state[1] == "H":
                reply, transfer, status, size = -1, delay, *((504, 198) if state[0] == "s" else (502, 209))
            else:
                reply, transfer, status, size = rng.randint(90, 700), delay, 200, rng.randint(900, 2900)
        elif request.method == "POST":
            reply, transfer, status, size = rng.randint(120, 900), rng.randint(0, 3), 200, ORDER_SIZE + rng.randint(-30, 30)
        else:
            reply, transfer, status, size = rng.randint(15, 240), rng.randint(0, 20), 200, 5000 + len(request.path) * 211
            if request.path.startswith("/api/seats"):
                size = rng.randint(2200, 2900)
                if rng.random() < server.errors:
                    status, size = 500, 612
        duration = connect + max(reply, 0) + transfer
        self.plan(time + duration, self.finish, request, (time, connect, reply), status, size, state, position)

    def finish(self, time, request, timers, status, size, state, position):
        server = request.server
        server.active -= 1
        sent, connect, reply = timers
        self.write(time, request, (sent - request.accepted - request.headers, connect, reply), status, size, state, position)
        if server.queue and server.active < server.limit:
            following = server.queue.popleft()
            server.served += 1
            self.connect(time, following, server.served - following.position)

    def write(self, time, request, timers, status, size, state, position):
        server, visitor = request.server, request.visitor
        self.behind[server.backend] -= 1
        accepted = self.start + timedelta(milliseconds=request.accepted)
        self.note(time, f"{visitor['address']}:{self.rng.randint(1024, 65000)} [{accepted:%d/%b/%Y:%H:%M:%S}."
                  f"{accepted.microsecond // 1000:03d}] fe_web {server.backend}/{server.name} {request.headers}/"
                  f"{'/'.join(map(str, timers))}/{time - request.accepted} {status} {size} - - {state}{request.cookie} "
                  f"{self.open}/{self.open}/{self.behind[server.backend]}/{server.active}/{request.retries} {position}/0 "
                  f'"{request.method} {request.path} HTTP/1.1"')
        self.open -= 1
        if server is not self.files:
            visitor["server"] = server
        self.step(time, visitor)

    def step(self, time, visitor):
        """Sends the next request of a visitor."""
        if visitor["path"]:
            method, path = visitor["path"].pop(0)
            pause = self.rng.randint(20, 300) if path in ASSETS else self.rng.randint(2 * SECOND, 40 * SECOND)
            self.plan(time + pause, self.accept, Request(visitor, method, path))

    def refuse(self, time, address):
        """A client that connects but never sends a complete request."""
        accepted = self.start + timedelta(milliseconds=time - 10002)
        self.note(time, f"{address}:{self.rng.randint(1024, 65000)} [{accepted:%d/%b/%Y:%H:%M:%S}."
                  f"{accepted.microsecond // 1000:03d}] fe_web fe_web/<NOSRV> -1/-1/-1/-1/10002 408 0 - - cR-- "
                  f'{self.open + 1}/{self.open + 1}/0/0/0 0/0 "<BADREQ>"')

    def switch(self, time, server, up, reason):
        """A health check changes the state of a server."""
        server.up = up
        active = sum(one.up for one in self.shop)
        end = (f"{active} active and 0 backup servers online. 0 sessions requeued, 0 total in queue." if up else
               f"{active} active and 0 backup servers left. {server.active} sessions active, 0 requeued, "
               f"{len(server.queue)} remaining in queue.")
        self.note(time, f"Server bk_shop/{server.name} is {'UP' if up else 'DOWN'}, reason: {reason}. {end}")

    def reload(self, time):
        """The old process hands over to a new one with the new configuration."""
        shop, static = self.rng.randint(150_000, 900_000), self.rng.randint(50_000, 300_000)
        for name, front, back in (("fe_web", shop + static, 0), ("bk_shop", 0, shop), ("bk_static", 0, static)):
            self.note(time - 1, f"Proxy {name} stopped (cumulated conns: FE: {front}, BE: {back}).")
        for server in self.shop:
            server.limit, server.up = self.limit, True


def periods(rng, start, end, length, pause):
    """Returns periods of trouble with pauses in between."""
    result, time = [], start + rng.randint(*pause) // 2
    while time < end:
        stop = time + rng.randint(*length)
        result.append((time, stop))
        time = stop + rng.randint(*pause)
    return result


def add_checks(balancer, rng, server, trouble, failed, until):
    """The health checks with the old settings: inter 20s fall 3 rise 2."""
    time, failures, successes, up = rng.randint(0, 20 * SECOND), 0, 0, True
    while time < until:
        bad = server.within(trouble, time)
        failures, successes = (failures + 1, 0) if bad else (0, successes + 1)
        if up and failures == 3:
            up = False
            delay = CHECK_LIMIT + 1 if "timeout" in failed else 1
            balancer.plan(time + delay, balancer.switch, server, False, failed)
        elif not up and successes == 2:
            up = True
            duration = rng.randint(2, 9)
            balancer.plan(time + duration, balancer.switch, server, True,
                          f"Layer7 check passed, code: 200, check duration: {duration}ms")
        time += 20 * SECOND


def config(names, old, fall, limit, patience):
    """Returns the configuration. Both versions are valid for HAProxy 3.0."""
    checks = "inter 20s fall 3 rise 2" if old else f"inter 15s fall {fall} rise 3"
    servers = "".join(f"    server {name} 10.30.0.{11 + index}:8080 check cookie {name}\n" for index, name in enumerate(names))
    return f"""global
    log /dev/log local0
    user haproxy
    group haproxy
    maxconn {4000 if old else 6000}

defaults
    log global
    mode http
    option httplog
    option httpclose
    option redispatch
    retries 3
    timeout connect 4s
    timeout client 30s
    timeout server {SERVER_LIMIT // SECOND}s
    timeout queue {patience // SECOND}s
    timeout http-request 10s
    timeout check {CHECK_LIMIT // SECOND if old else 3}s

frontend fe_web
    bind :80
    acl is_static path_beg /static/
    use_backend bk_static if is_static
    default_backend bk_shop

backend bk_shop
    balance roundrobin
    cookie SRV insert indirect nocache
    option httpchk
    http-check send meth GET uri /health ver HTTP/1.1 hdr Host tickets.example
    http-check expect status 200
    default-server {checks} maxconn {limit * 4 if old else limit}
{servers}
backend bk_static
{'' if old else '    compression algo gzip' + chr(10) + '    compression type text/css application/javascript' + chr(10)}\
    server files1 10.30.0.21:8080 check
"""


def create(seed):
    """Returns (files, answers)."""
    rng = random.Random(f"crossroads:{seed}")
    start = datetime(2026, rng.randint(2, 11), rng.randint(2, 26), tzinfo=timezone.utc)
    names = rng.sample(NAMES, 3)
    state = rng.choice(["sH", "SH", "sD", "SD"])
    fall, limit, patience = rng.randint(70, 99), rng.choice([6, 8]), rng.randint(14, 24) * SECOND
    change = DAY + rng.randint(5 * HOUR, 8 * HOUR)

    # One server shows many errors of the application, one restarts often, one is the cause.
    shop = [Server("bk_shop", name, limit * 4, errors) for name, errors in zip(names, (0.16, 0.004, 0.004))]
    _, unstable, faulty = shop
    balancer = Balancer(rng, start, shop, Server("bk_static", "files1", 10 ** 9), state, change, limit, patience)
    faulty.outages = periods(rng, 0, 2 * DAY, (9 * MINUTE, 15 * MINUTE), (28 * MINUTE, 42 * MINUTE))
    unstable.restarts = periods(rng, 0, 2 * DAY, (80 * SECOND, 150 * SECOND), (18 * MINUTE, 32 * MINUTE))
    # The change happens while both servers work.
    while any(server.within(trouble, moment) for moment in range(change - 2 * MINUTE, change + MINUTE, 10 * SECOND)
              for server, trouble in ((faulty, faulty.outages), (unstable, unstable.restarts))):
        change += MINUTE
    balancer.change = change

    wrong = ('Layer7 wrong status, code: 503, info: "Service Unavailable", check duration: 4ms' if state[0] == "S"
             else f"Layer7 timeout, check duration: {CHECK_LIMIT + 1}ms")
    add_checks(balancer, rng, faulty, faulty.outages, wrong, change - MINUTE)
    add_checks(balancer, rng, unstable, unstable.restarts,
               'Layer4 connection problem, info: "Connection refused", check duration: 0ms', change - MINUTE)
    balancer.plan(change, balancer.reload)

    addresses = [f"{net}.{host}" for net in ("192.0.2", "198.51.100", "203.0.113") for host in range(1, 255)]

    def visit(time, orders, short=False):
        path = [("GET", rng.choice(["/", "/events"]))]
        if not short:
            path += [("GET", f"/event/{rng.randint(100, 180)}") for _ in range(rng.randint(0, 2))]
            path += [("GET", rng.choice(list(ASSETS)))] * (rng.random() < 0.7)
            path += [("GET", f"/api/seats?event={rng.randint(100, 180)}")]
        path += [("POST", "/order")] * orders
        visitor = {"address": rng.choice(addresses), "server": None, "path": path}
        method, first = path.pop(0)
        balancer.plan(time, balancer.accept, Request(visitor, method, first))

    for day in range(2):
        for _ in range(4700):
            hour = rng.triangular(0, 24, 15) if rng.random() < 0.8 else rng.uniform(0, 24)
            visit(int(day * DAY + min(hour, 23.9) * HOUR), rng.random() < 0.62)
        for _ in range(60):
            balancer.plan(day * DAY + rng.randint(HOUR, 23 * HOUR), balancer.refuse, rng.choice(addresses))

    # The sale of a popular event starts while the faulty server has its problem.
    sale, until = rng.choice([period for period in faulty.outages if DAY + 12 * HOUR < period[0] < DAY + 21 * HOUR])
    sale += rng.randint(20, 90) * SECOND
    unstable.restarts = [period for period in unstable.restarts if period[1] < sale - 2 * MINUTE or period[0] > sale + 8 * MINUTE]
    hold = SERVER_LIMIT if state[0] == "s" else 18 * SECOND
    for _ in range(int(3 * 1.45 * limit / hold * 200 * SECOND)):
        visit(sale + rng.randint(0, 200 * SECOND), True, short=True)

    balancer.run()
    # The log ends at midnight, like the day.
    lines = sorted((line for line in balancer.lines if line[0] < 2 * DAY), key=lambda line: line[0])
    first = "".join(text for time, text in lines if time < DAY)
    second = "".join(text for time, text in lines if time >= DAY)

    failed = sum(f"bk_shop/{faulty.name} " in text and f" - - {state}" in text and '"POST /order ' in text for _, text in lines)
    waits = [int(text.split(" fe_web ")[1].split()[1].split("/")[1]) for _, text in lines
             if " fe_web bk_" in text and " - - sQ" not in text]
    answers = {
        "server": faulty.name,
        "state": state,
        "setting": f"fall {fall}",
        "queue": str(max(waits)),
        "orders": str(failed),
    }
    names.sort()
    return {"haproxy.log.1": first, "haproxy.log": second,
            "haproxy-before.cfg": config(names, True, fall, limit, patience),
            "haproxy-after.cfg": config(names, False, fall, limit, patience)}, answers
