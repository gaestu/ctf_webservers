"""Creates the logs of four web servers and the matching answers from a seed.

The same seed always gives the same files and answers. All logs cover the same
72 hours around the change to summer time in Europe.
"""
import gzip
import json
import random
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

HOUR = 3600
LENGTH = 72 * HOUR
MONITOR = "10.70.0.9"

NAMES = ["atrium", "mezzanine", "rotunda", "passage", "terrace", "gallery", "pavilion", "arcade"]
EUROPE = ["Europe/Vienna", "Europe/Berlin", "Europe/Copenhagen", "Europe/Prague", "Europe/Warsaw", "Europe/Madrid"]
AMERICA = ["America/New_York", "America/Toronto"]  # changed to summer time some weeks before
NO_CHANGE = ["Asia/Tokyo", "Asia/Singapore", "Asia/Dubai", "Africa/Nairobi", "Asia/Bangkok"]

AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:143.0) Gecko/20100101 Firefox/143.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.6 Safari/605.1.15",
    "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Mobile Safari/537.36",
]
PAGES = {"/": 9120, "/floors": 6210, "/offers": 12044, "/gifts": 8733, "/shoes": 10415, "/kitchen": 9986,
         "/toys": 11302, "/garden": 7719, "/restaurant": 4580, "/contact": 3911, "/returns": 5127}

CONFIGS = {
    "nginx": {
        "etc/nginx/nginx.conf": """user www-data;
worker_processes auto;
pid /run/nginx.pid;

events { worker_connections 768; }

http {
    include /etc/nginx/mime.types;
    access_log /var/log/nginx/access.log;
    error_log /var/log/nginx/error.log;
    sendfile on;

    server {
        listen 80;
        server_name @name@.lindner.example;
        root /srv/www;
    }
}
""",
        "etc/logrotate.d/nginx": """/var/log/nginx/*.log {
    daily
    rotate 14
    compress
    delaycompress
    notifempty
    create 0640 www-data adm
    sharedscripts
    postrotate
        invoke-rc.d nginx rotate >/dev/null 2>&1
    endscript
}
"""},
    "apache": {
        "etc/apache2/sites-enabled/store.conf": """LogFormat "%v %>s %B %{ms}T %{%d.%m.%Y %H:%M:%S}t %a \\"%r\\" \\"%{User-Agent}i\\"" store

<VirtualHost *:80>
    ServerName @name@.lindner.example
    DocumentRoot /srv/www
    ErrorLog ${APACHE_LOG_DIR}/error.log
    CustomLog ${APACHE_LOG_DIR}/access.log store
</VirtualHost>
""",
        "etc/logrotate.d/apache2": """/var/log/apache2/*.log {
    daily
    dateext
    rotate 14
    compress
    delaycompress
    notifempty
    create 640 root adm
    sharedscripts
    postrotate
        invoke-rc.d apache2 reload >/dev/null 2>&1
    endscript
}
"""},
    "caddy": {
        "etc/caddy/Caddyfile": """@name@.lindner.example {
	root * /srv/www
	file_server
	log {
		output file /var/log/caddy/access.log {
			roll_size 1MiB
			roll_keep 14
		}
		format json
	}
}
"""},
    "haproxy": {
        "etc/haproxy/haproxy.cfg": """global
    log 127.0.0.1:514 local0
    maxconn 2000
    user haproxy
    group haproxy

defaults
    log     global
    mode    http
    option  httplog
    timeout connect 5s
    timeout client  30s
    timeout server  30s

frontend store
    bind :80
    default_backend pages

backend pages
    balance roundrobin
    server page1 10.70.0.21:8080 check
    server page2 10.70.0.22:8080 check
""",
        "etc/rsyslog.d/49-haproxy.conf": """$ModLoad imudp
$UDPServerAddress 127.0.0.1
$UDPServerRun 514

:programname, startswith, "haproxy" {
  action(type="omfile" file="/var/log/haproxy.log" template="RSYSLOG_TraditionalFileFormat")
  stop
}
""",
        "etc/logrotate.d/haproxy": """/var/log/haproxy.log {
    daily
    rotate 14
    missingok
    notifempty
    compress
    delaycompress
    postrotate
        /usr/lib/rsyslog/rsyslog-rotate
    endscript
}
"""},
}


class Server:
    def __init__(self, rng, name, software, zone, start):
        self.rng, self.name, self.software, self.zone = rng, name, software, ZoneInfo(zone)
        self.zone_name, self.start, self.requests = zone, start, []

    def add(self, second, client, path, agent, status=200, size=None):
        # Every request begins and ends in the first half of the same second. All formats agree on its time, and
        # rounding gives the same second as dropping the fraction.
        time = self.start + int(second) + self.rng.uniform(0.05, 0.3)
        self.requests.append((time, self.rng.uniform(0.001, 0.18), client, path, agent, status,
                              PAGES.get(path, 153) if size is None else size))

    def local(self, time):
        return datetime.fromtimestamp(time, self.zone)

    def line(self, request):
        time, duration, client, path, agent, status, size = request
        port, local = self.rng.randint(32800, 60900), self.local(time)
        if self.software == "nginx":
            return (f'{client} - - [{local:%d/%b/%Y:%H:%M:%S %z}] "GET {path} HTTP/1.1" {status} {size} "-" '
                    f'"{agent}"\n')
        if self.software == "apache":
            return (f"{self.name}.lindner.example {status} {size} {int(duration * 1000)} {local:%d.%m.%Y %H:%M:%S} "
                    f'{client} "GET {path} HTTP/1.1" "{agent}"\n')
        if self.software == "haproxy":
            connect, wait = self.rng.randint(0, 1), int(duration * 1000)
            count = self.rng.randint(1, 6)
            return (f"{local:%b} {local.day:2} {local:%H:%M:%S} {self.name} haproxy[612]: {client}:{port} "
                    f"[{local:%d/%b/%Y:%H:%M:%S}.{local.microsecond // 1000:03}] store pages/page{self.rng.randint(1, 2)} "
                    f'0/0/{connect}/{wait}/{wait + connect} {status} {size + 190} - - ---- {count}/{count}/0/0/0 0/0 '
                    f'"GET {path} HTTP/1.1"\n')
        return json.dumps({
            "level": "info", "ts": round(time + duration, 7), "logger": "http.log.access.log0", "msg": "handled request",
            "request": {"remote_ip": client, "remote_port": str(port), "client_ip": client, "proto": "HTTP/1.1",
                        "method": "GET", "host": f"{self.name}.lindner.example", "uri": path,
                        "headers": {"User-Agent": [agent], "Accept": ["*/*"]}},
            "bytes_read": 0, "user_id": "", "duration": round(duration, 9), "size": size, "status": status,
            "resp_headers": {"Server": ["Caddy"], "Content-Type": ["text/html; charset=utf-8"]},
        }, separators=(",", ":")) + "\n"

    def write(self):
        """Returns the log files after rotation, as logrotate and Caddy name them."""
        entries = [(request[0] + request[1], self.line(request)) for request in
                   sorted(self.requests, key=lambda request: request[0] + request[1])]
        if self.software == "caddy":
            return self.write_caddy(entries)
        days = {}
        for time, line in entries:
            days.setdefault(self.local(time).date(), []).append(line)
        path = {"nginx": "var/log/nginx/access.log", "apache": "var/log/apache2/access.log",
                "haproxy": "var/log/haproxy.log"}[self.software]
        files = {}
        for age, day in enumerate(sorted(days, reverse=True)):
            ending = f"-{day + timedelta(days=1):%Y%m%d}" if self.software == "apache" else f".{age}"
            text = "".join(days[day])
            if age == 0:
                files[path] = text
            elif age == 1:
                files[path + ending] = text
            else:
                files[f"{path}{ending}.gz"] = gzip.compress(text.encode(), mtime=0)
        return files

    def write_caddy(self, entries):
        files, lines, size = {}, [], 0
        for time, line in entries:
            if size + len(line) > 1024 * 1024:
                moment = datetime.fromtimestamp(time + 0.002, timezone.utc)
                name = f"access-{moment:%Y-%m-%dT%H-%M-%S}.{moment.microsecond // 1000:03}-size.log.gz"
                files[f"var/log/caddy/{name}"] = gzip.compress("".join(lines).encode(), mtime=0)
                lines, size = [], 0
            lines.append(line)
            size += len(line)
        return files | {"var/log/caddy/access.log": "".join(lines)}


def add_traffic(server, clients):
    rng, second = server.rng, server.rng.randint(0, 20)
    for second in range(rng.randint(0, 20), LENGTH, 60):
        server.add(second, MONITOR, "/healthz", "uptime-check/1.2", size=3)
    for _ in range(900):
        client, agent = rng.choice(clients), rng.choice(AGENTS)
        second = rng.uniform(0, LENGTH - 600)
        for _ in range(rng.randint(1, 5)):
            missing = rng.random() < 0.04
            server.add(second, client, rng.choice(["/favicon.ico", "/sale", "/menu.pdf"]) if missing
                       else rng.choice(list(PAGES)), agent, status=404 if missing else 200)
            second += rng.uniform(4, 90)


def plan_visits(rng, servers, changing, change):
    """Returns the visits of the customer as (second, server). The last one is after the change of the clocks."""
    while True:
        order = rng.sample(servers, 4)
        times = [change - rng.uniform(4, 8) * HOUR]
        while len(times) < 4:
            times.append(times[-1] + rng.uniform(0.6, 2) * HOUR)
        # The times as written in the logs must not lead to the right order.
        written = [server.local(server.start + time).replace(tzinfo=timezone.utc) if server.software != "caddy"
                   else datetime.fromtimestamp(server.start + time, timezone.utc) for time, server in zip(times, order)]
        if written != sorted(written):
            break
    visits = list(zip(times, order))
    end = max(times[-1] + HOUR, change + 2 * HOUR) + rng.uniform(0, 7) * HOUR
    for _ in range(3):
        index = rng.randint(0, 2)
        visits.append((rng.uniform(times[index + 1] + 600, end - 1200), order[index]))
    return visits + [(end, changing)], order


def create(seed):
    """Returns (files, answers)."""
    rng = random.Random(f"rotating-doors:{seed}")
    # In Europe, summer time begins on the last Sunday in March at 01:00 UTC.
    year = rng.choice([2024, 2025, 2026])
    sunday = max(day for day in range(25, 32) if datetime(year, 3, day).weekday() == 6)
    change_at = datetime(year, 3, sunday, 1, tzinfo=timezone.utc).timestamp()
    change = rng.randint(34, 40) * HOUR
    start = int(change_at - change)

    # One server in Europe writes local time. Caddy is there as well, but always writes UTC.
    writing, *others = rng.sample(["nginx", "apache", "haproxy"], 3)
    europe = rng.choice(EUROPE)
    zones = {writing: europe, "caddy": europe, others[0]: rng.choice(AMERICA), others[1]: rng.choice(NO_CHANGE)}
    names = rng.sample(NAMES, 4)
    servers = [Server(rng, name, software, zone, start) for name, (software, zone) in zip(names, zones.items())]
    changing = servers[0]

    # Some addresses begin with the address of the customer.
    net, host = rng.choice(["192.0.2", "198.51.100", "203.0.113"]), rng.randint(2, 24)
    customer = f"{net}.{host}"
    similar = [f"{net}.{host}{digit}" for digit in rng.sample(range(10), 4)]
    clients = [f"{n}.{h}" for n in ("192.0.2", "198.51.100", "203.0.113") for h in range(1, 255)]
    clients = rng.sample([client for client in clients if client not in (customer, *similar)], 250)
    for server in servers:
        add_traffic(server, clients)

    visits, order = plan_visits(rng, servers, changing, change)
    agent, seconds = rng.choice(AGENTS), []
    for second, server in visits:
        for _ in range(rng.randint(2, 7)):
            server.add(second, customer, rng.choice(list(PAGES)), agent)
            seconds.append(int(second))
            second += rng.uniform(5, 70)
    # The same applies to the time between the first and the last request.
    first, last = order[0].requests, changing.requests
    index = min((i for i, request in enumerate(first) if request[2] == customer), key=lambda i: first[i][0])
    first[index] = (int(first[index][0]) + 0.05, 0.004, *first[index][2:])
    index = max((i for i, request in enumerate(last) if request[2] == customer), key=lambda i: last[i][0])
    last[index] = (int(last[index][0]) + 0.27, 0.1, *last[index][2:])
    for server in servers:
        for address in similar:
            for second in (rng.uniform(HOUR, 20 * HOUR), rng.uniform(52, 70) * HOUR):
                server.add(second, address, rng.choice(list(PAGES)), rng.choice(AGENTS))

    # One server lost less than an hour, which is shorter than the hour that the changed clock skips.
    broken = rng.choice(servers[1:])
    while True:
        gap = start + rng.uniform(8, 64) * HOUR
        gap_end = gap + rng.uniform(33, 54) * 60
        if not any(server is broken and gap - 900 < start + second < gap_end + 300 for second, server in visits):
            break
    before = max(int(request[0]) for request in broken.requests if request[0] < gap)
    after = min(int(request[0]) for request in broken.requests if request[0] > gap_end)
    broken.requests = [request for request in broken.requests if not gap <= request[0] <= gap_end]

    files = {"request.txt": f"""Request for information about stored data

A customer wants to know when he visited our four websites. His address was {customer}.
Please also write down what is missing in the archive, so that our answer is complete.
"""}
    for server in sorted(servers, key=lambda server: server.name):
        files[f"{server.name}/etc/timezone"] = f"{server.zone_name}\n"
        for path, text in CONFIGS[server.software].items():
            files[f"{server.name}/{path}"] = text.replace("@name@", server.name)
        for path, content in server.write().items():
            files[f"{server.name}/{path}"] = content

    hours, rest = divmod(max(seconds) - min(seconds), HOUR)
    utc = lambda time: f"{datetime.fromtimestamp(time, timezone.utc):%Y-%m-%d %H:%M:%S}"
    answers = {
        "order": ", ".join(server.name for server in order),
        "duration": f"{hours:02}:{rest // 60:02}:{rest % 60:02}",
        "gap_start": utc(before),
        "gap_end": utc(after),
        "changing": changing.name,
    }
    return files, answers
