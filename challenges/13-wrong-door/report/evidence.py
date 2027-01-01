"""Creates the configuration and logs of two proxies and a shop, and the matching answers from a seed.

The same seed always gives the same files and answers.
"""
import ipaddress
import random
from datetime import datetime, timedelta, timezone

SITE = "linden-pharmacy.example"
OUTER, STANDBY, INNER, SHOP = "10.30.0.5", "10.30.0.6", "10.30.1.8", "10.30.2.11"
MONITOR, COUNTER = "10.30.0.20", "10.30.2.40"
TRUSTED = [OUTER, STANDBY, "127.0.0.1", "fd30::/64"]
TOO_WIDE = ["0.0.0.0/0", "128.0.0.0/1", "192.0.0.0/2", "192.0.0.0/3"]
DAY = 10 * 3600

BROWSERS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:143.0) Gecko/20100101 Firefox/143.0",
    "Mozilla/5.0 (X11; Linux x86_64; rv:143.0) Gecko/20100101 Firefox/143.0",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.6 Mobile/15E148 Safari/604.1",
    "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Mobile Safari/537.36",
]
PAGES = {"/": 9120, "/products/vitamins": 15310, "/products/first-aid": 13877, "/products/skin-care": 17042,
         "/products/tea": 8764, "/delivery": 5230, "/contact": 4102, "/cart": 7391}
ASSETS = {"/static/shop.css": 18422, "/static/shop.js": 40218, "/static/linden.svg": 3310}

HOSTS = f"""127.0.0.1    localhost
{OUTER}    gate1     # outer proxy
{STANDBY}    gate2     # outer proxy, standby
{MONITOR}   watch1    # monitoring
{INNER}    inner1    # inner proxy
{SHOP}   shop1     # shop application
{COUNTER}   counter1  # orders by telephone
"""

NGINX_CONF = """user www-data;
worker_processes auto;
pid /run/nginx.pid;
error_log /var/log/nginx/error.log;

events {
    worker_connections 1024;
}

http {
    include /etc/nginx/mime.types;
    default_type application/octet-stream;
    server_tokens off;
    sendfile on;

    include /etc/nginx/conf.d/*.conf;
}
"""

OUTER_CONF = f"""log_format outer '$remote_addr - $remote_user [$time_local] "$request" $status $body_bytes_sent '
                 '"$http_user_agent" $request_id';

server {{
    listen 80;
    server_name {SITE};
    access_log /var/log/nginx/access.log outer;

    location /static/ {{
        root /srv/www/shop;
        expires 1h;
    }}

    location / {{
        proxy_pass http://{INNER};
        proxy_set_header Host $host;
        proxy_set_header X-Request-ID $request_id;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    }}
}}
"""

INNER_CONF = f"""log_format inner '$remote_addr - $remote_user [$time_local] "$request" $status $body_bytes_sent '
                 '"$http_x_forwarded_for" $http_x_request_id';

server {{
    listen 80;
    server_name {SITE};
    access_log /var/log/nginx/access.log inner;

    location = /healthz {{
        return 200 "ok\\n";
    }}

    location / {{
        proxy_pass http://{SHOP}:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Request-ID $http_x_request_id;
        proxy_set_header X-Real-IP $remote_addr;
    }}
}}
"""

SHOP_CONF = f"""[server]
listen = "{SHOP}:8000"
log_file = "/var/log/shop/shop.log"

[client]
address_header = "X-Real-IP"
accept_header_from = ["{INNER}"]

[orders]
max_quantity = 20
on_violation = "block_client"
"""


def real_ip(connection, forwarded, networks):
    """The address that nginx uses with real_ip_header X-Forwarded-For and real_ip_recursive on."""
    address, entries = connection, forwarded.split(", ") if forwarded else []
    while entries and any(ipaddress.ip_address(address) in network for network in networks):
        address = entries.pop()
    return address


class Day:
    """Sends requests through both proxies and writes the three logs."""

    def __init__(self, rng, networks):
        self.rng, self.networks = rng, networks
        self.start = datetime(2026, rng.randint(1, 12), rng.randint(1, 28), 7, tzinfo=timezone.utc)
        self.outer, self.inner, self.shop = [], [], []
        self.order = rng.randint(20000, 80000)
        self.blocked_from = {}

    def stamp(self, second):
        return f"{self.start + timedelta(seconds=int(second)):%d/%b/%Y:%H:%M:%S} +0000"

    def log(self, second, level, name, text):
        time = self.start + timedelta(seconds=second)
        self.shop.append((second, f"{time:%Y-%m-%d %H:%M:%S},{time.microsecond // 1000:03d} {level} {name} {text}\n"))

    def request(self, second, client, agent, method, path, size, header="", handler=None):
        """One request by a customer. HANDLER is the part of the shop that answers it."""
        identifier = f"{self.rng.getrandbits(128):032x}"
        status = 200
        if not path.startswith("/static/"):
            forwarded = f"{header}, {client}" if header else client
            seen = real_ip(OUTER, forwarded, self.networks)
            status, size = self.answer(second, seen, identifier, size, handler)
            self.inner.append((second + 0.02, f'{seen} - - [{self.stamp(second + 0.02)}] "{method} {path} HTTP/1.0" '
                                              f'{status} {size} "{forwarded}" {identifier}\n'))
        self.outer.append((second + 0.03, f'{client} - - [{self.stamp(second + 0.03)}] "{method} {path} HTTP/1.1" '
                                          f'{status} {size} "{agent}" {identifier}\n'))
        return status

    def answer(self, second, seen, identifier, size, handler):
        if self.blocked_from.get(seen, DAY * 2) <= second:
            self.log(second, "INFO", "shop.guard", f"request refused: client={seen} is blocked request={identifier}")
            return 403, 1184
        return handler(second, seen, identifier) if handler else (200, size)

    def place_order(self, outcome):
        def handler(second, seen, identifier):
            self.order += self.rng.randint(1, 4)
            text = (f"order=LP-{self.order} client={seen} items={self.rng.randint(1, 6)} "
                    f"total={self.rng.randint(450, 9800) / 100:.2f} request={identifier}")
            if outcome == "accepted":
                self.log(second, "INFO", "shop.orders", f"accepted {text}")
                return 201, 612
            if outcome == "declined":
                self.log(second, "INFO", "shop.orders", f"declined {text} reason=payment")
                return 402, 540
            self.log(second, "WARNING", "shop.orders", f"declined {text} reason=max_quantity")
            self.log(second + 0.001, "WARNING", "shop.guard", f"client={seen} blocked request={identifier}")
            self.blocked_from[seen] = second + 0.002
            return 422, 571
        return handler


def visits(rng, client, agent, header, orders, span=(0, DAY - 1500)):
    """The requests of one customer as (second, arguments). HEADER returns the X-Forwarded-For value to send."""
    for outcome in orders:
        second = rng.uniform(*span)
        for index in range(rng.randint(1, 6)):
            page = rng.choice(list(PAGES))
            yield second, (client, agent, "GET", page, PAGES[page], header())
            if index == 0:
                for asset in rng.sample(list(ASSETS), rng.randint(1, 3)):
                    yield second + rng.uniform(0.1, 1), (client, agent, "GET", asset, ASSETS[asset])
            second += rng.uniform(4, 90)
        if outcome:
            yield second, (client, agent, "POST", "/orders", 0, header(), outcome)


def create(seed):
    """Returns (files, answers)."""
    rng = random.Random(f"wrong-door:{seed}")
    wide = rng.choice(TOO_WIDE)
    trusted = [*TRUSTED, wide]
    rng.shuffle(trusted)
    networks = [ipaddress.ip_network(entry) for entry in trusted]
    day = Day(rng, networks)

    addresses = [f"{net}.{host}" for net in ("192.0.2", "198.51.100", "203.0.113") for host in range(1, 255)]
    rng.shuffle(addresses)
    culprit, victim, own, offices = addresses[0], addresses[1], addresses[2:5], addresses[5:9]
    customers = addresses[9:420]

    plan = []
    for client in customers:
        orders = rng.choices(["accepted", "declined", None], [5, 1, 4], k=rng.randint(1, 4))
        plan += visits(rng, client, rng.choice(BROWSERS), lambda: "", orders)
    # These customers use software that adds the header: their own address, or the one in the office network.
    for client in own:
        plan += visits(rng, client, rng.choice(BROWSERS), lambda client=client: client,
                       ["accepted", *rng.choices(["accepted", "declined", None], k=rng.randint(2, 5))])
    for client in offices:
        local = f"{rng.choice(['192.168.1', '192.168.178', '10.0.0', '172.16.4'])}.{rng.randint(10, 200)}"
        plan += visits(rng, client, rng.choice(BROWSERS), lambda local=local: local,
                       ["accepted", "declined", *rng.choices(["accepted", None], k=rng.randint(1, 4))])

    # One customer sends a different address each time, sometimes two.
    def invented():
        return ", ".join(rng.sample(customers, 2 if rng.random() < 0.2 else 1))

    agent, blocked_at = rng.choice(BROWSERS), rng.uniform(4 * 3600, 7 * 3600)
    plan += visits(rng, culprit, agent, invented, ["accepted"] * rng.randint(8, 30) + ["declined"] * rng.randint(2, 6))
    plan += visits(rng, culprit, agent, lambda: "", ["accepted", None])
    plan.append((blocked_at, (culprit, agent, "POST", "/orders", 0, victim, "blocked")))
    agent = rng.choice(BROWSERS)
    plan += visits(rng, victim, agent, lambda: "", ["accepted", "accepted"], (0, blocked_at - 800))
    plan += visits(rng, victim, agent, lambda: "", ["accepted", None, "accepted"], (blocked_at + 60, DAY - 1500))

    for second in range(rng.randint(0, 9), DAY, 30):
        plan.append((second, None))
    for _ in range(rng.randint(9, 20)):  # staff enter orders by telephone, without the outer proxy
        plan.append((rng.uniform(0, DAY), COUNTER))

    headers = wrong = 0
    for second, arguments in sorted(plan, key=lambda item: item[0]):
        if arguments is None:
            day.inner.append((second, f'{MONITOR} - - [{day.stamp(second)}] "GET /healthz HTTP/1.1" 200 3 "-" -\n'))
        elif arguments == COUNTER:
            status, size = day.place_order("accepted")(second, COUNTER, "-")
            day.inner.append((second, f'{COUNTER} - - [{day.stamp(second)}] "POST /orders HTTP/1.1" {status} {size} "-" -\n'))
        else:
            client, agent, method, path, size, header, outcome = (*arguments, "", None)[:7]
            status = day.request(second, client, agent, method, path, size, header,
                                 day.place_order(outcome) if outcome else None)
            headers += bool(header)
            wrong += status == 201 and real_ip(OUTER, f"{header}, {client}" if header else client, networks) != client

    realip = "".join(f"set_real_ip_from {entry};\n" for entry in trusted)
    files = {
        "hosts": HOSTS,
        "outer/nginx.conf": NGINX_CONF,
        "outer/conf.d/shop.conf": OUTER_CONF,
        "outer/access.log": "".join(line for _, line in sorted(day.outer)),
        "inner/nginx.conf": NGINX_CONF,
        "inner/conf.d/realip.conf": f"{realip}real_ip_header X-Forwarded-For;\nreal_ip_recursive on;\n",
        "inner/conf.d/shop.conf": INNER_CONF,
        "inner/access.log": "".join(line for _, line in sorted(day.inner)),
        "shop/shop.toml": SHOP_CONF,
        "shop/shop.log": "".join(line for _, line in sorted(day.shop)),
    }
    answers = {"address": culprit, "headers": str(headers), "setting": f"set_real_ip_from {wide};", "orders": str(wrong)}
    return files, answers
