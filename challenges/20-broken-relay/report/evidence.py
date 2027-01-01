"""Creates the configuration, logs and file listing of a radio station's web server, and the matching answers.

The same seed always gives the same files and answers.
"""
import random
from collections import Counter
from datetime import datetime, timedelta, timezone

SITE = "www.relay-fm.example"
ROOT = "/srv/www/relay/public"
SOCKET = "/run/php/php8.4-fpm.sock"
DAY = 16 * 3600  # from 06:00 to 22:00
SLOW = 5  # seconds until PHP-FPM writes an entry to the slow log

BROWSERS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:143.0) Gecko/20100101 Firefox/143.0",
    "Mozilla/5.0 (X11; Linux x86_64; rv:143.0) Gecko/20100101 Firefox/143.0",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.6 Mobile/15E148 Safari/604.1",
    "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Mobile Safari/537.36",
]
PAGES = ["programme", "shows", "charts", "news", "concerts"]
SCRIPTS = ["overview.php", "entries.php", "listing.php", "board.php", "detail.php"]
ZONES = ["perip", "visitors", "clients", "hosts", "guests", "remote", "addresses", "callers"]
SHOWS = ["night-train", "morning-call", "blue-hour", "static-age", "long-wave", "vinyl-room", "side-b", "low-tide",
         "test-tone", "second-set", "dead-air", "early-shift"]
CATEGORIES = ["interviews", "sessions", "features", "concerts", "reports", "plays", "readings", "talks"]
STUDIO_SOCKETS = [  # the path in the configuration of nginx, and the one in the configuration of PHP-FPM
    ("/run/php/php8.3-studio.sock", "/run/php/php8.4-studio.sock"),
    ("/run/php/studio.sock", "/run/php/php8.4-studio.sock"),
    ("/run/php/php8.4-studio.sock", "/run/php/studio.sock"),
    ("/run/php/php8.4-fpm-studio.sock", "/run/php/php8.4-studio.sock"),
    ("/run/php-fpm/studio.sock", "/run/php/studio.sock"),
    ("/run/php/php-studio.sock", "/run/php/php8.4-studio.sock"),
]
# Lines of a PHP stack trace, as in the slow log.
TRACES = {
    "overview.php": [("curl_exec()", "lib/Http.php", 88), ("get()", "lib/Overview.php", 41)],
    "entries.php": [("execute()", "lib/Database.php", 63), ("query()", "lib/Entries.php", 120)],
    "listing.php": [("execute()", "lib/Database.php", 63), ("query()", "lib/Listing.php", 77)],
    "board.php": [("file_get_contents()", "lib/Board.php", 29)],
    "detail.php": [("curl_exec()", "lib/Http.php", 88), ("get()", "lib/Detail.php", 52)],
    "export.php": [("fputcsv()", "lib/Export.php", 140), ("write()", "lib/Export.php", 98)],
}


class Setup:
    """The choices that depend on the seed."""

    def __init__(self, rng):
        self.scripts = dict(zip(PAGES, rng.sample(SCRIPTS, len(PAGES))))
        self.timeout = rng.choice([20, 30, 45])
        self.wrong_socket, self.studio_socket = rng.choice(STUDIO_SOCKETS)

        # The limits for voting (requests) and for streams (connections). Only one of them answers with the default 503.
        self.vote_zone, self.stream_zone, self.search_zone = rng.sample(ZONES, 3)
        self.unavailable = rng.choice(["vote", "stream"])

        # The value for uploads is set for the whole server, for one location or in the http block.
        small, middle, large = rng.choice([1, 2, 3, 4]), rng.choice([12, 16, 20, 24]), rng.choice([32, 48, 64])
        self.body_place = rng.choice(["http", "server", "location"])
        self.http_body, self.server_body, self.prefix_body = small, middle, large
        self.upload_body = rng.choice([5, 7, 9]) if self.body_place == "location" else None
        if self.body_place == "http":
            self.http_body, self.server_body = middle, None
        self.body = {"http": self.http_body, "server": self.server_body, "location": self.upload_body}[self.body_place]

        self.max_children = rng.choice([8, 10, 12, 16])


def configuration(setup, rng):
    rewrites = "".join(f"    rewrite ^/{page}/([a-z0-9-]+)$ /{script}?id=$1 last;\n"
                       for page, script in setup.scripts.items())
    server_body = f"    client_max_body_size {setup.server_body}m;\n" if setup.server_body else ""
    upload = (f"""
    location = /demo/upload.php {{
        client_max_body_size {setup.upload_body}m;
        include snippets/php.conf;
    }}
""" if setup.upload_body else "")
    vote = "" if setup.unavailable == "vote" else "        limit_req_status 429;\n"
    stream = "" if setup.unavailable == "stream" else "        limit_conn_status 429;\n"
    zones = [f"limit_req_zone $binary_remote_addr zone={setup.vote_zone}:10m rate=1r/s;\n",
             f"limit_req_zone $binary_remote_addr zone={setup.search_zone}:10m rate=2r/s;\n",
             f"limit_conn_zone $binary_remote_addr zone={setup.stream_zone}:10m;\n"]
    rng.shuffle(zones)

    return {
        "nginx/nginx.conf": f"""user www-data;
worker_processes 1;
pid /run/nginx.pid;
error_log /var/log/nginx/error.log warn;

events {{
    worker_connections 768;
}}

http {{
    include /etc/nginx/mime.types;
    default_type application/octet-stream;
    sendfile on;
    server_tokens off;
    client_max_body_size {setup.http_body}m;

    log_format timed '$remote_addr - $remote_user [$time_local] "$request" $status $body_bytes_sent '
                     '"$http_referer" "$http_user_agent" $request_time';
    access_log /var/log/nginx/access.log timed;

    include /etc/nginx/conf.d/*.conf;
    include /etc/nginx/sites-enabled/*;
}}
""",
        "nginx/conf.d/limits.conf": "".join(zones),
        "nginx/snippets/php.conf": f"""try_files $uri =404;
include fastcgi_params;
fastcgi_param SCRIPT_FILENAME $document_root$fastcgi_script_name;
fastcgi_pass unix:{SOCKET};
""",
        "nginx/sites-enabled/relay": f"""server {{
    listen 80;
    server_name {SITE};
    root {ROOT};
    index index.php;
{server_body}    fastcgi_read_timeout {setup.timeout}s;

{rewrites}
    location / {{
        try_files $uri $uri/ =404;
    }}

    location /recordings/ {{
        expires 7d;
    }}

    location /demo/ {{
        client_max_body_size {setup.prefix_body}m;
    }}
{upload}
    location /live/ {{
        limit_conn {setup.stream_zone} 3;
{stream}    }}

    location = /vote.php {{
        limit_req zone={setup.vote_zone} burst=5 nodelay;
{vote}        include snippets/php.conf;
    }}

    location = /search.php {{
        limit_req zone={setup.search_zone} burst=10 nodelay;
        limit_req_status 429;
        include snippets/php.conf;
    }}

    location = /export.php {{
        fastcgi_read_timeout 300s;
        include snippets/php.conf;
    }}

    location ~ ^/studio/.+\\.php$ {{
        try_files $uri =404;
        include fastcgi_params;
        fastcgi_param SCRIPT_FILENAME $document_root$fastcgi_script_name;
        fastcgi_pass unix:{setup.wrong_socket};
    }}

    location ~ \\.php$ {{
        include snippets/php.conf;
    }}
}}
""",
        "php/8.4/fpm/php-fpm.conf": """[global]
pid = /run/php/php8.4-fpm.pid
error_log = /var/log/php8.4-fpm.log
include=/etc/php/8.4/fpm/pool.d/*.conf
""",
        "php/8.4/fpm/php.ini": """[PHP]
max_execution_time = 30
memory_limit = 128M
error_reporting = E_ALL
display_errors = Off
log_errors = On
post_max_size = 72M
upload_max_filesize = 64M
""",
        "php/8.4/fpm/pool.d/www.conf": f"""[www]
user = www-data
group = www-data
listen = {SOCKET}
listen.owner = www-data
listen.group = www-data
pm = dynamic
pm.max_children = {setup.max_children}
pm.start_servers = 4
pm.min_spare_servers = 2
pm.max_spare_servers = 6
request_slowlog_timeout = {SLOW}s
slowlog = /var/log/php8.4-fpm.$pool.slow.log
""",
        "php/8.4/fpm/pool.d/studio.conf": f"""[studio]
user = studio
group = studio
listen = {setup.studio_socket}
listen.owner = www-data
listen.group = www-data
pm = ondemand
pm.max_children = 4
""",
    }


def permissions(rng):
    """Returns (files, blocked directory). Files map a path to (mode, owner, group, size)."""
    files = {}

    def directory(path, mode="drwxr-xr-x", owner="deploy", group="www-data"):
        files[path] = (mode, owner, group, 4096)

    def file(path, size, mode="-rw-r--r--", owner="deploy", group="www-data"):
        files[path] = (mode, owner, group, size)

    base = ROOT.rpartition("/")[0]
    directory(base)
    directory(f"{base}/backup", "drwx------", "deploy", "deploy")
    file(f"{base}/backup/site-{rng.randint(2023, 2025)}.tar.gz", rng.randint(10 ** 7, 10 ** 8),
         "-rw-------", "deploy", "deploy")
    directory(f"{base}/config", "drwxr-x---")
    file(f"{base}/config/site.php", rng.randint(700, 1900), "-rw-r-----")
    directory(f"{base}/lib")
    for name in sorted({source for trace in TRACES.values() for _, source, _ in trace}):
        file(f"{base}/{name}", rng.randint(2000, 9000))
    directory(ROOT)
    for name in ["index.php", "search.php", "vote.php", "export.php", *SCRIPTS]:
        file(f"{ROOT}/{name}", rng.randint(900, 6000))
    for name in ("demo", "studio", "assets", "live", "recordings"):
        directory(f"{ROOT}/{name}")
    file(f"{ROOT}/demo/upload.php", rng.randint(1500, 3000))
    for name in ("login.php", "schedule.php"):
        file(f"{ROOT}/studio/{name}", rng.randint(1500, 5000), owner="studio", group="studio")
    for name in ("site.css", "site.js", "logo.svg", "studio.jpg"):
        file(f"{ROOT}/assets/{name}", rng.randint(3000, 180000))
    for hour in rng.sample(range(24), 5):
        file(f"{ROOT}/live/hour-{hour:02d}.mp3", rng.randint(3 * 10 ** 7, 6 * 10 ** 7), owner="editor", group="editors")

    folders = []
    for category in sorted(rng.sample(CATEGORIES, 4)):
        for show in rng.sample(SHOWS, 3):
            folders.append((f"{ROOT}/recordings/{category}", show))
    for category, show in folders:
        for path in (category, f"{category}/{show}"):
            directory(path, owner="editor", group="editors")
        for year in (2025, 2026):
            directory(f"{category}/{show}/{year}", owner="editor", group="editors")
            for episode in sorted(rng.sample(range(1, 53), 4)):
                file(f"{category}/{show}/{year}/{show}-{episode:02d}.mp3", rng.randint(10 ** 7, 5 * 10 ** 7),
                     owner="editor", group="editors")

    # nginx belongs to the group of the first folder, but not to the group of the second one.
    allowed, blocked = rng.sample(folders, 2)
    while allowed[0] == blocked[0]:
        allowed, blocked = rng.sample(folders, 2)
    other = rng.choice([folder for folder in folders if folder not in (allowed, blocked)])
    directory("/".join(other), "drwxr-xr-x", "editor", "producers")
    directory("/".join(allowed), "drwxr-x---", "editor", "editors")
    blocked = blocked[0] if rng.random() < 0.5 else "/".join(blocked)
    directory(blocked, rng.choice(["drwxr-x---", "drwxr-xr--", "drwx--x---"]), "editor", "producers")
    return files, blocked


def listing(tops, files, day):
    """The output of "ls -laR" for some directories."""
    parts, inside = [], Counter(name.rpartition("/")[0] for name, entry in files.items() if entry[0][0] == "d")
    for path in sorted(path for path, entry in files.items() if entry[0][0] == "d"):
        if not any(path == top or path.startswith(f"{top}/") for top in tops):
            continue
        parent = path.rpartition("/")[0]
        rows = [(".", files[path]), ("..", files.get(parent, ("drwxr-xr-x", "root", "root", 4096)))]
        rows += [(name.rpartition("/")[2], files[name]) for name in sorted(files) if name.rpartition("/")[0] == path]
        links = []
        for name, (mode, *_) in rows:
            target = {".": path, "..": parent}.get(name, f"{path}/{name}")
            links.append(2 + inside[target] + (name == ".." and parent not in files) if mode[0] == "d" else 1)
        widths = [max(len(str(value)) for value in column) for column in
                  (links, *([row[1][index] for row in rows] for index in (1, 2, 3)))]
        memory = path.startswith("/run")  # directories in memory use no blocks
        total = sum((row[1][3] + 4095) // 4096 * 4 for row in rows if not (memory and row[1][0][0] == "d"))
        lines = [f"{path}:", f"total {total}"]
        for count, (name, (mode, owner, group, size)) in zip(links, rows):
            target = {".": path, "..": parent}.get(name, f"{path}/{name}")
            age = sum(target.encode()) * 7919 % (80 * 24 * 60)  # minutes, the same for each mention of a file
            changed = day if memory else day - timedelta(days=4, minutes=age)
            lines.append(f"{mode} {count:>{widths[0]}} {owner:<{widths[1]}} {group:<{widths[2]}} {size:>{widths[3]}} "
                         f"{changed:%b} {changed.day:>2} {changed:%H:%M} {name}")
        parts.append("\n".join(lines) + "\n")
    return "\n".join(parts)


GROUPS = """root:x:0:
adm:x:4:deploy
www-data:x:33:
deploy:x:1000:
editor:x:1001:
editors:x:1002:editor,www-data
producers:x:1003:editor,studio
studio:x:1004:
"""


class Limit:
    """The counter of limit_req for one client."""

    def __init__(self, rate, burst):
        self.rate, self.burst, self.excess, self.last = rate, burst, 0, None

    def exceeded(self, second):
        """Returns the excess for the error log if the request is rejected."""
        now = int(second * 1000)
        if self.last is None:
            excess = 0
        else:
            excess = max(0, self.excess - self.rate * (now - self.last) + 1000)
        if excess > self.burst * 1000:
            return f"{excess // 1000}.{excess % 1000:03d}"
        self.excess, self.last = excess, now
        return None


class Server:
    """Collects requests and writes the logs of nginx and PHP-FPM."""

    def __init__(self, rng, setup, files, blocked):
        self.rng, self.setup, self.files, self.blocked = rng, setup, files, blocked
        self.start = datetime(2026, rng.randint(1, 12), rng.randint(1, 28), 6, tzinfo=timezone.utc)
        # The administrator restarts nginx and PHP-FPM five times.
        self.restarts = sorted(rng.sample(range(2 * 3600, DAY - 3600, 2400), 5))
        self.restarts = [second + rng.randint(0, 900) for second in self.restarts]
        self.requests, self.php, self.slow = [], [], []

    def recordings(self, blocked):
        """The addresses of all recordings that nginx can read, or of those that it cannot read."""
        paths = [path for path in self.files if path.endswith(".mp3") and "/recordings/" in path]
        return [path.removeprefix(ROOT) for path in paths if path.startswith(f"{self.blocked}/") == blocked]

    def free(self, second, duration=0):
        """No request may run during a restart, so that each error has one cause."""
        return 0 <= second and second + duration < DAY and not any(
            second - 5 < restart < second + duration + 45 for restart in self.restarts)

    def pick(self, duration=0):
        while True:
            second = self.rng.uniform(600, DAY - 600)
            if self.free(second, duration):
                return second

    def add(self, second, client, agent, path, status=200, size=0, *, method="GET", duration=None, user="-",
            referrer="-", problem=None, level="error", upstream=None):
        duration = self.rng.uniform(0.02, 0.4) if duration is None else duration
        if self.free(second, duration):
            self.requests.append((second, len(self.requests), duration, client, agent, method, path, status, size,
                                  user, referrer, problem, level, upstream))

    def file(self, second, client, agent, path, **options):
        size = self.files[ROOT + path][3]
        self.add(second, client, agent, path, 200, size, duration=size / self.rng.uniform(4e6, 9e6), **options)

    def period(self, second):
        return sum(restart <= second for restart in self.restarts)

    def stamp(self, second):
        return f"[{self.start + timedelta(seconds=int(second)):%d-%b-%Y %H:%M:%S}]"

    def log_php(self, second, *lines):
        for line in lines:
            self.php.append((second, len(self.php), f"{self.stamp(second)} {line}\n"))

    def slow_script(self, second, script, query):
        """PHP-FPM looks for slow requests every few seconds and writes a stack trace."""
        waited = self.rng.uniform(SLOW + 0.01, SLOW + 1.6)
        child = 1000 + self.period(second) * 2000 + self.rng.randint(1, 1900)
        path, base = f"{ROOT}/{script}", ROOT.rpartition("/")[0]
        self.log_php(second + waited,
                     f"WARNING: [pool www] child {child}, script '{path}' (request: \"GET /{script}{query}\") "
                     f"executing too slow ({waited:.6f} sec), logging",
                     f"NOTICE: child {child} stopped for tracing", f"NOTICE: about to trace {child}",
                     f"NOTICE: finished trace of {child}")
        address = 0x7F0000000000 + (self.rng.getrandbits(36) << 4 & 0xFFFFFF000) + 0x200
        trace = "".join(f"[0x{address - index * 0x70:016x}] {call} {base}/{source}:{line}\n"
                        for index, (call, source, line) in
                        enumerate([*TRACES[script], ("[INCLUDE_OR_EVAL]()", f"public/{script}", 12)]))
        self.slow.append((second + waited, f"\n{self.stamp(second + waited)}  [pool www] pid {child}\n"
                                           f"script_filename = {path}\n{trace}"))

    def write(self):
        access, errors = [], []
        workers = [self.rng.randint(900, 1400) + index * 2100 for index in range(6)]
        connection = period = temporary = 0
        for (second, number, duration, client, agent, method, path, status, size, user, referrer, problem, level,
             upstream) in sorted(self.requests):
            if self.period(second) != period:
                connection, temporary, period = 0, 0, self.period(second)
            connection += self.rng.randint(1, 3)
            end, request = second + duration, f"{method} {path} HTTP/1.1"
            time = self.start + timedelta(seconds=int(end))
            access.append((end, number, f'{client} - {user} [{time:%d/%b/%Y:%H:%M:%S} +0000] "{request}" {status} '
                                        f'{size} "{referrer}" "{agent}" {duration:.3f}\n'))
            if problem:
                if "temporary file" in problem:
                    temporary += 1
                    number = f"{temporary:010d}"
                    problem = problem.format(number=number, folders=f"{number[-1]}/{number[-3:-1]}")
                line = (f"{time:%Y/%m/%d %H:%M:%S} [{level}] {workers[period]}#{workers[period]}: *{connection} "
                        f'{problem}, client: {client}, server: {SITE}, request: "{request}"')
                line += f', upstream: "fastcgi://unix:{upstream}"' if upstream else ""
                line += f', host: "{SITE}"' + (f', referrer: "{referrer}"' if referrer != "-" else "")
                errors.append((end, number, f"{line}\n"))
        for restart in self.restarts:
            self.log_php(restart, "NOTICE: Terminating ...", "NOTICE: exiting, bye-bye!")
            self.log_php(restart + 1, f"NOTICE: fpm is running, pid {1000 + self.period(restart) * 2000}",
                         "NOTICE: ready to handle connections", "NOTICE: systemd monitor interval set to 10000ms")
        return {"access.log": access, "error.log": errors, "php8.4-fpm.log": self.php,
                "php8.4-fpm.www.slow.log": self.slow}


def add_visitors(server, clients):
    """Ordinary visits, with the small problems that every server has."""
    rng, setup = server.rng, server.setup
    sizes = {page: rng.randint(6000, 24000) for page in ["", *PAGES]}
    recordings = server.recordings(blocked=False)
    for _ in range(1700):
        client, agent, second, referrer = rng.choice(clients), rng.choice(BROWSERS), rng.uniform(0, DAY - 900), "-"
        for index in range(rng.randint(1, 5)):
            page = rng.choice(["", *PAGES])
            path = f"/{page}/{rng.choice(SHOWS)}" if page else "/"
            notice = not page and rng.random() < 0.04
            server.add(second, client, agent, path, 200, sizes[page] + rng.randint(0, 900), referrer=referrer,
                       problem='FastCGI sent in stderr: "PHP message: PHP Deprecated:  Function strftime() is '
                               f'deprecated since 8.1, use IntlDateFormatter::format() instead in {ROOT}/index.php on line 31" '
                               "while reading response header from upstream" if notice else None,
                       upstream=f"{SOCKET}:" if notice else None)
            referrer = f"http://{SITE}{path}"
            if index == 0:
                for asset in rng.sample(["site.css", "site.js", "logo.svg", "studio.jpg"], 3):
                    server.file(second + rng.uniform(0.5, 1.5), client, agent, f"/assets/{asset}", referrer=referrer)
            elif rng.random() < 0.1:
                server.add(second + 9, client, agent, f"/search.php?q={rng.choice(SHOWS)}", 200,
                           rng.randint(3000, 9000), referrer=referrer)
            elif rng.random() < 0.12:
                server.file(second + 7, client, agent, rng.choice(recordings), referrer=referrer)
            elif rng.random() < 0.02:
                path = rng.choice(recordings).replace(".mp3", ".ogg")
                server.add(second + 7, client, agent, path, 404, 146, duration=0, referrer=referrer,
                           problem=f'open() "{ROOT}{path}" failed (2: No such file or directory)')
            second += rng.uniform(15, 150)


def add_uploads(server, clients):
    rng, body = server.rng, server.setup.body * 2 ** 20
    values = [server.setup.http_body, server.setup.server_body, server.setup.prefix_body]
    above = min(value for value in values if value and value > server.setup.body) * 2 ** 20
    for _ in range(rng.randint(14, 30)):
        server.add(server.pick(), rng.choice(clients), rng.choice(BROWSERS), "/demo/upload.php", 200,
                   rng.randint(400, 600), method="POST", duration=rng.uniform(1, 6), level="warn",
                   problem="a client request body is buffered to a temporary file /var/lib/nginx/body/{number}")
    for index in range(rng.randint(9, 20)):
        size = rng.randint(int(body * 1.05), int(above * 0.95)) if index < 5 else rng.randint(body + 1, body * 5)
        server.add(server.pick(), rng.choice(clients), rng.choice(BROWSERS), "/demo/upload.php", 413, 176,
                   method="POST", duration=rng.uniform(0, 0.004),
                   problem=f"client intended to send too large body: {size} bytes")


def add_limited(server, clients):
    """A few clients that vote, search or listen too often."""
    rng, setup = server.rng, server.setup
    clients, unavailable, too_many = iter(clients), (503, 190), (429, 162)
    vote, stream = (unavailable, too_many) if setup.unavailable == "vote" else (too_many, unavailable)
    for path, zone, rate, burst, refused, runs in (("/vote.php", setup.vote_zone, 1, 5, vote, 9),
                                                   ("/search.php?q=", setup.search_zone, 2, 10, too_many, 6)):
        for _ in range(rng.randint(runs - 3, runs)):
            client, agent, second, limit = next(clients), rng.choice(BROWSERS), server.pick(60), Limit(rate, burst)
            method = "POST" if path == "/vote.php" else "GET"
            for _ in range(rng.randint(24, 45)):
                target = path if method == "POST" else path + rng.choice(SHOWS)
                excess = limit.exceeded(second)
                if excess:
                    server.add(second, client, agent, target, *refused, method=method, duration=0,
                               problem=f'limiting requests, excess: {excess} by zone "{zone}"')
                else:
                    server.add(second, client, agent, target, 200, rng.randint(300, 2000), method=method)
                second += rng.uniform(0.05, 0.3)
    streams = [path.removeprefix(ROOT) for path in server.files if path.startswith(f"{ROOT}/live/")]
    for _ in range(rng.randint(6, 9)):
        client, agent, second = next(clients), rng.choice(BROWSERS), server.pick(700)
        for index in range(rng.randint(5, 12)):
            if index < 3:
                path = rng.choice(streams)
                server.add(second, client, agent, path, 200, server.files[ROOT + path][3],
                           duration=rng.uniform(60, 600))
            else:
                server.add(second, client, agent, rng.choice(streams), *stream, duration=0,
                           problem=f'limiting connections by zone "{setup.stream_zone}"')
            second += rng.uniform(0.2, 4)


def add_slow(server, clients):
    """Several scripts are slow, but nginx gives up on only one of them. Returns this script."""
    rng, setup = server.rng, server.setup
    page, *others = rng.sample(PAGES, 3)

    def slow(second, page, duration, **options):
        name = rng.choice(SHOWS)
        if server.free(second, duration):
            server.add(second, rng.choice(clients), rng.choice(BROWSERS), f"/{page}/{name}", duration=duration,
                       **options)
            server.slow_script(second, setup.scripts[page], f"?id={name}")

    for _ in range(rng.randint(2, 3)):
        begin = server.pick(600)
        for _ in range(rng.randint(5, 9)):
            slow(begin + rng.uniform(0, 400), page, setup.timeout + rng.uniform(0.001, 0.02), status=504, size=160,
                 problem="upstream timed out (110: Connection timed out) while reading response header from upstream",
                 upstream=SOCKET)
        server.log_php(begin + rng.uniform(100, 300), f"WARNING: [pool www] server reached pm.max_children setting "
                                                      f"({setup.max_children}), consider raising it")
    for other in others:
        for _ in range(rng.randint(28, 45)):
            slow(server.pick(setup.timeout), other, rng.uniform(7, setup.timeout - 3), size=rng.randint(9000, 20000))
    for _ in range(rng.randint(3, 6)):
        second, duration = server.pick(300), rng.uniform(setup.timeout + 15, 280)
        server.add(second, "10.40.0.7", BROWSERS[1], "/export.php", 200, rng.randint(10 ** 6, 10 ** 7),
                   duration=duration, level="warn", upstream=f"{SOCKET}:",
                   problem="an upstream response is buffered to a temporary file "
                           "/var/lib/nginx/fastcgi/{folders}/{number} while reading upstream")
        server.slow_script(second, "export.php", "")
    return setup.scripts[page]


def add_studio(server):
    rng, socket = server.rng, server.setup.wrong_socket
    for _ in range(rng.randint(18, 40)):
        path = rng.choice(["/studio/login.php", "/studio/schedule.php"])
        server.add(server.pick(), f"10.40.0.{rng.randint(11, 16)}", rng.choice(BROWSERS[:3]), path, 502, 150,
                   duration=0, level="crit", upstream=f"{socket}:",
                   problem=f"connect() to unix:{socket} failed (2: No such file or directory) "
                           "while connecting to upstream")


def add_blocked(server, clients):
    rng, paths = server.rng, server.recordings(blocked=True)
    for _ in range(rng.randint(20, 45)):
        path = rng.choice(paths)
        server.add(server.pick(), rng.choice(clients), rng.choice(BROWSERS), path, 403, 146, duration=0,
                   problem=f'open() "{ROOT}{path}" failed (13: Permission denied)')


def create(seed):
    """Returns (files, answers)."""
    rng = random.Random(f"broken-relay:{seed}")
    setup = Setup(rng)
    tree, blocked = permissions(rng)
    server = Server(rng, setup, tree, blocked)

    addresses = [f"{net}.{host}" for net in ("192.0.2", "198.51.100", "203.0.113") for host in range(1, 255)]
    rng.shuffle(addresses)
    limited, clients = addresses[:40], addresses[40:520]
    add_visitors(server, clients)
    add_uploads(server, clients)
    add_limited(server, limited)
    script = add_slow(server, clients)
    add_studio(server)
    add_blocked(server, clients)

    run = {"/run": ("drwxr-xr-x", "root", "root", 640),
           "/run/php": ("drwxr-xr-x", "www-data", "www-data", 100),
           "/run/php/php8.4-fpm.pid": ("-rw-r--r--", "root", "root", 5)}
    for socket in (SOCKET, setup.studio_socket):
        run[socket] = ("srw-rw----", "www-data", "www-data", 0)
    evening = server.start + timedelta(seconds=server.restarts[-1] + 1)
    files = configuration(setup, rng)
    for name, entries in server.write().items():
        files[f"logs/{name}"] = "".join(entry[-1] for entry in sorted(entries))
    files["system/permissions.txt"] = listing(["/run/php"], run, evening) + "\n" + listing(
        [ROOT.rpartition("/")[0]], tree, server.start)
    files["system/groups.txt"] = GROUPS
    answers = {"body": f"client_max_body_size {setup.body}m;", "socket": setup.wrong_socket,
               "limit": setup.vote_zone if setup.unavailable == "vote" else setup.stream_zone,
               "script": script, "directory": blocked}
    return files, answers
