"""Creates the logs of one night and the matching answers from a seed.

The same seed always gives the same files and answers.
"""
import random
from datetime import datetime, timedelta, timezone

SITE = "hotel.example"
ROOT = "/var/www/hotel"
MONITOR, PORTER = "10.20.0.5", "10.20.0.14"

PAGES = {"/": 8412, "/rooms": 11930, "/breakfast": 5204, "/directions": 6118, "/prices": 7345,
         "/booking": 9876, "/contact": 4410, "/history": 12077, "/garden": 6903}
ASSETS = {"/static/site.css": 14220, "/static/site.js": 30518, "/static/logo.svg": 2931,
          "/static/lobby.jpg": 184332, "/static/garden.jpg": 221045}
ADMIN = {"/admin/": 3120, "/admin/bookings": 15873, "/admin/pages": 4288, "/admin/pages/home": 6650}
NOT_FOUND, UNAUTHORIZED = 153, 179

BROWSERS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:143.0) Gecko/20100101 Firefox/143.0",
    "Mozilla/5.0 (X11; Linux x86_64; rv:143.0) Gecko/20100101 Firefox/143.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.6 Safari/605.1.15",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.6 Mobile/15E148 Safari/604.1",
    "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Mobile Safari/537.36",
]
CRAWLER = "Mozilla/5.0 (compatible; LanternBot/2.1; +https://lantern.example/bot)"
SCANNERS = ["SiteProbe/1.4", "Mozilla/5.0 (compatible; WebSurvey/3.0)", "DirWalk/0.9"]
TOOLS = ["curl/8.14.1", "curl/8.5.0", "Wget/1.21.4", "Wget/1.25.0", "python-requests/2.31.0",
         "python-requests/2.32.5", "Go-http-client/1.1", "HTTPie/3.2.4"]

WORDS = ["backup", "old", "test", "dev", "data", "files", "private", "export", "import", "config", "db",
         "logs", "tmp", "new", "beta", "shop", "mail", "portal", "intranet", "staff", "upload", "archive",
         "reports", "invoices", "guests", "login", "panel", "setup", "api", "status"]
ENDINGS = ["", "/", ".zip", ".bak", ".old", ".txt", ".html", ".sql", ".tar.gz", ".json"]
STAFF = ["mira", "jonas", "elif", "tomas", "ines", "ruben"]
UNKNOWN = ["admin", "root", "hotel", "manager", "reception", "webmaster", "office", "booking", "support",
           "info", "test", "user", "operator", "backup", "service", "director"]


class Night:
    """Collects requests and writes them in the log formats of nginx."""

    def __init__(self, rng):
        self.rng = rng
        self.start = datetime(2026, rng.randint(1, 12), rng.randint(1, 28), 22, tzinfo=timezone.utc)
        self.requests = []

    def add(self, second, client, agent, path, status, size, *, method="GET", user="-", referrer="-", problem=None):
        self.requests.append((second, len(self.requests), client, agent, path, status, size, method, user,
                              referrer, problem))

    def missing(self, second, client, agent, path):
        self.add(second, client, agent, path, 404, NOT_FOUND,
                 problem=f'open() "{ROOT}{path}" failed (2: No such file or directory)')

    def time(self, second):
        return self.start + timedelta(seconds=int(second))

    def write(self):
        access, errors, connection = [], [], self.rng.randint(4000, 9000)
        for second, _, client, agent, path, status, size, method, user, referrer, problem in sorted(self.requests):
            connection += self.rng.randint(1, 3)
            time, request = self.time(second), f"{method} {path} HTTP/1.1"
            access.append(f'{client} - {user} [{time:%d/%b/%Y:%H:%M:%S} +0000] "{request}" {status} {size} '
                          f'"{referrer}" "{agent}"\n')
            if problem:
                errors.append(f"{time:%Y/%m/%d %H:%M:%S} [error] 31#31: *{connection} {problem}, client: {client}, "
                              f'server: {SITE}, request: "{request}", host: "{SITE}"\n')
        return "".join(access), "".join(errors)


def wrong_login(user, known):
    return f'user "{user}": password mismatch' if known else f'user "{user}" was not found in "/etc/nginx/.htpasswd"'


def add_guests(night, clients, defaced_at, defaced_size):
    rng = night.rng
    for _ in range(1250):
        client, agent = rng.choice(clients), rng.choice(BROWSERS)
        second, referrer = rng.uniform(0, 28000), "-"
        for index in range(rng.randint(1, 5)):
            page = "/" if index == 0 and rng.random() < 0.6 else rng.choice(list(PAGES))
            size = defaced_size if page == "/" and second >= defaced_at else PAGES[page]
            night.add(second, client, agent, page, 200, size, referrer=referrer)
            referrer = f"https://{SITE}{page}"
            if index == 0:
                cached = rng.random() < 0.3
                for asset in rng.sample(list(ASSETS), 3):
                    night.add(second + rng.uniform(0.1, 1.5), client, agent, asset,
                              304 if cached else 200, 0 if cached else ASSETS[asset], referrer=referrer)
            if rng.random() < 0.02:
                night.missing(second + 2, client, agent, rng.choice(["/room", "/menu.pdf", "/favicon.ico", "/spa"]))
            second += rng.uniform(5, 120)


def add_services(night, crawler, defaced_at, defaced_size):
    """Harmless clients that send more requests than the intruder."""
    rng = night.rng
    for second in range(rng.randint(0, 5), 28800, 6):
        night.add(second, MONITOR, "uptime-check/1.2", "/healthz", 200, 3)
    for _ in range(3200):
        second, page = rng.uniform(0, 28800), rng.choice(list(PAGES))
        if rng.random() < 0.03:
            night.missing(second, crawler, CRAWLER, f"/offers/{rng.randint(2014, 2022)}")
        else:
            size = defaced_size if page == "/" and second >= defaced_at else PAGES[page]
            night.add(second, crawler, CRAWLER, page, 200, size)


def add_porter(night, porter):
    """The night porter uses the admin pages every two hours."""
    rng = night.rng
    for hour in (0, 2, 4, 6):
        second = hour * 3600 + rng.uniform(300, 2400)
        night.add(second, PORTER, BROWSERS[1], "/admin/", 401, UNAUTHORIZED)
        if hour == 2:
            second += 6
            night.add(second, PORTER, BROWSERS[1], "/admin/", 401, UNAUTHORIZED, user=porter,
                      problem=wrong_login(porter, known=True))
        for page in ("/admin/", "/admin/bookings"):
            second += rng.uniform(5, 40)
            night.add(second, PORTER, BROWSERS[1], page, 200, ADMIN[page], user=porter)


def add_noise(night, clients):
    """Small probes, as every public server sees them."""
    rng = night.rng
    for client in clients:
        second, agent = rng.uniform(600, 28000), rng.choice(SCANNERS + TOOLS)
        for _ in range(rng.randint(3, 25)):
            night.missing(second, client, agent, f"/{rng.choice(WORDS)}{rng.choice(ENDINGS)}")
            second += rng.uniform(0.2, 3)
        if rng.random() < 0.6:
            user = rng.choice(UNKNOWN)
            night.add(second, client, agent, "/admin/", 401, UNAUTHORIZED, user=user,
                      problem=wrong_login(user, known=False))


def create(seed):
    """Returns (files, answers)."""
    rng = random.Random(f"night-shift:{seed}")
    night = Night(rng)

    addresses = [f"{net}.{host}" for net in ("192.0.2", "198.51.100", "203.0.113") for host in range(1, 255)]
    rng.shuffle(addresses)
    intruder, crawler, noise, guests = addresses[0], addresses[1], addresses[2:14], addresses[14:500]
    porter, victim = rng.sample(STAFF, 2)
    tool = rng.choice(TOOLS)

    # The scan
    second = rng.uniform(3 * 3600, 5 * 3600)
    paths = [f"/{word}{ending}" for word in WORDS for ending in ENDINGS]
    paths += [f"/{first}-{other}" for first in WORDS for other in WORDS if first != other]
    scanner = rng.choice(SCANNERS)
    for path in rng.sample(paths, rng.randint(850, 1150)):
        second += rng.uniform(0.05, 0.5)
        night.missing(second, intruder, scanner, path)
    for page in ("/", "/contact"):
        second += 0.4
        night.add(second, intruder, scanner, page, 200, PAGES[page])
    night.add(second + 0.4, intruder, scanner, "/admin/", 401, UNAUTHORIZED)

    # Guessing passwords
    second += rng.uniform(200, 900)
    unknown = rng.sample(UNKNOWN, rng.randint(6, 13))
    guesses = [(user, False) for user in unknown for _ in range(rng.randint(1, 4))]
    guesses += [(victim, True)] * rng.randint(9, 30)
    rng.shuffle(guesses)
    for user, known in guesses:
        second += rng.uniform(0.5, 4)
        night.add(second, intruder, tool, "/admin/", 401, UNAUTHORIZED, user=user, problem=wrong_login(user, known))

    # Signed in: look around and replace the home page
    second += rng.uniform(2, 6)
    signed_in = second
    for page in ADMIN:
        night.add(second, intruder, tool, page, 200, ADMIN[page], user=victim)
        second += rng.uniform(8, 60)
    night.add(second, intruder, tool, "/admin/pages/home", 302, 0, method="POST", user=victim)
    defaced_at, defaced_size = second, rng.randint(700, 1900)
    night.add(second + 2, intruder, tool, "/", 200, defaced_size)

    add_guests(night, guests, defaced_at, defaced_size)
    add_services(night, crawler, defaced_at, defaced_size)
    add_porter(night, porter)
    add_noise(night, noise)

    access, errors = night.write()
    answers = {
        "client": intruder,
        "names": str(len(unknown)),
        "time": f"{night.time(signed_in):%H:%M:%S}",
        "agent": tool,
        "bytes": str(sum(request[6] for request in night.requests if request[2] == intruder)),
    }
    return {"access.log": access, "error.log": errors}, answers
