"""Creates the configuration, pages and logs of a bakery and the matching answers from a seed.

The same seed always gives the same files and answers. The servers "cache" and
"origin" run with the configuration and the pages created here.
"""
import random
from datetime import datetime, timedelta, timezone
from itertools import product

SITE = "http://www.millstone.example"
CACHE, OFFICE = "10.30.0.10", "10.30.0.21"
NOT_FOUND = 146  # size of the error page of nginx
HOUR = 3600
END = 10 * HOUR

PRICE_LISTS = {"bread": "Bread", "rolls": "Rolls", "cakes": "Cakes", "pastries": "Pastries", "tarts": "Tarts",
               "biscuits": "Biscuits", "rusks": "Rusks", "pretzels": "Pretzels"}
VARIANT_PAGES = {"offers": "Offers", "catering": "Catering", "vouchers": "Vouchers", "leftovers": "Leftovers"}
PARAMETERS = {
    "lang": ["de", "en", "fr", "it"],
    "branch": ["mill", "harbour", "station", "castle"],
    "pack": ["single", "box", "crate"],
    "day": ["weekday", "saturday", "sunday"],
    "unit": ["piece", "kilo", "dozen"],
    "delivery": ["pickup", "van", "bicycle"],
}
GOODS = ["Rye", "Spelt", "Walnut", "Poppy seed", "Cardamom", "Plum", "Linseed", "Oat", "Honey", "Onion", "Barley",
         "Hazelnut", "Cinnamon", "Apricot", "Pumpkin seed", "Buttermilk", "Sesame", "Caraway"]
BROWSERS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:143.0) Gecko/20100101 Firefox/143.0",
    "Mozilla/5.0 (X11; Linux x86_64; rv:143.0) Gecko/20100101 Firefox/143.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.6 Safari/605.1.15",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.6 Mobile/15E148 Safari/604.1",
    "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Mobile Safari/537.36",
]
STYLE = "body { max-width: 40em; margin: 2em auto; font: 1em/1.5 serif; color: #3b2a1a; }\ntd { padding-right: 2em; }\n"

NGINX = """worker_processes 1;
pid /tmp/nginx.pid;
error_log /var/log/nginx/error.log warn;

events {{ worker_connections 512; }}

http {{
    include /etc/nginx/mime.types;
    server_tokens off;
    client_body_temp_path /tmp/body;
    proxy_temp_path /tmp/proxy;
    fastcgi_temp_path /tmp/fastcgi;
    uwsgi_temp_path /tmp/uwsgi;
    scgi_temp_path /tmp/scgi;
{body}}}
"""
CACHE_SERVER = """
    log_format cache '$remote_addr - $remote_user [$time_local] "$request" $status $body_bytes_sent '
                     '"$http_referer" "$http_user_agent" $upstream_cache_status';
    access_log /var/log/nginx/access.log cache;

    proxy_cache_path /var/cache/nginx/pages levels=1:2 keys_zone=pages:2m max_size=16m inactive=24h use_temp_path=off;
    proxy_cache_key "{key}";

    resolver 127.0.0.11 valid=10s;
    upstream origin {{
        zone origin 64k;
        server origin:8080 resolve;
    }}

    server {{
        listen 8080;
        server_name www.millstone.example;

        proxy_cache pages;
        proxy_cache_valid 200 5m;
        proxy_set_header Host $host;
        add_header X-Cache-Status $upstream_cache_status;

        location / {{
            proxy_pass http://origin;
        }}
{locations}
        location = /healthz {{
            access_log off;
            return 200 "ok\\n";
        }}
    }}
"""
ORIGIN_SERVER = """
    access_log /var/log/nginx/access.log combined;

{maps}
    server {{
        listen 8080;
        server_name www.millstone.example;
        root /srv/evidence/origin/html;

        location / {{
            add_header Cache-Control "max-age=300";
            try_files $uri $uri.html $uri/index.html =404;
        }}
{locations}
        # The office uploads new price lists here.
        location /upload/ {{
            alias /srv/evidence/origin/html/;
            dav_methods PUT;
            client_max_body_size 64k;
            allow {office};
            deny all;
        }}

        location = /healthz {{
            access_log off;
            return 200 "ok\\n";
        }}
    }}
"""


def render(rng, title, notes, rows):
    """Returns a page with a price table."""
    goods = rng.sample(GOODS, rows)
    table = "".join(f"  <tr><td>{name}</td><td>{rng.randint(12, 95) / 10:.2f}</td></tr>\n" for name in goods)
    lines = "".join(f"<p>{note}</p>\n" for note in notes)
    return (f'<!doctype html>\n<html lang="en">\n<head><meta charset="utf-8"><title>{title}</title>'
            f'<link rel="stylesheet" href="/site.css"></head>\n<body>\n<h1>Millstone Bakery: {title}</h1>\n'
            f"{lines}<table>\n{table}</table>\n</body>\n</html>\n")


def unique_page(rng, used, title, notes, rows):
    """Returns a page with a size that no other page has, so the logs show which one was sent."""
    while True:
        page = render(rng, title, notes, rng.randint(*rows))
        if len(page) not in used:
            used.add(len(page))
            return page


def location(path, *lines):
    return f"\n        location = /{path} {{\n" + "".join(f"            {line}\n" for line in lines) + "        }\n"


def create(seed):
    """Returns (files, answers)."""
    rng = random.Random(f"stale-bread:{seed}")
    midnight = datetime(2026, rng.randint(1, 12), rng.randint(2, 28), tzinfo=timezone.utc)
    today, yesterday = f"{midnight:%-d %B %Y}", f"{midnight - timedelta(days=1):%-d %B %Y}"

    # Lifetimes in seconds: what the origin allows and what the cache does
    price_paths = rng.sample(list(PRICE_LISTS), 5)
    stale, harmless, short, *_ = price_paths
    variant = rng.choice(list(VARIANT_PAGES))
    allowed = {path: 60 * rng.choice([5, 10, 15, 20]) for path in price_paths}
    allowed[short] = 60 * rng.choice([20, 30])
    allowed |= {variant: rng.choice([60, 90, 120, 150]), "": 300, "site.css": 24 * HOUR}
    stale_hours, harmless_hours = rng.choice([4, 5, 6]), rng.choice([8, 12, 24])
    kept = allowed | {stale: stale_hours * HOUR, short: 60 * rng.choice([2, 5, 10])}

    # The cache key contains two of the three parameters that matter.
    parameters = rng.sample(list(PARAMETERS), 3)
    missing = rng.choice(parameters)
    in_key = [name for name in parameters if name != missing]

    # Pages: the price lists of yesterday and today, and one page for each combination of parameters
    used, pages, old_sizes = set(), {}, {}
    for path in price_paths:
        title = PRICE_LISTS[path]
        old_sizes[path] = len(unique_page(rng, used, title, [f"Prices of {yesterday}"], (6, 14)))
        pages[path] = unique_page(rng, used, title, [f"Prices of {today}"], (6, 14))
    for values in product(*(PARAMETERS[name] for name in parameters)):
        notes = [f"{name.capitalize()}: {value}" for name, value in zip(parameters, values)]
        pages[f"{variant}/{'-'.join(values)}"] = unique_page(rng, used, VARIANT_PAGES[variant], notes, (3, 16))
    links = "".join(f'<li><a href="/{path}">{PRICE_LISTS[path]}</a></li>\n' for path in sorted(price_paths))
    pages["index"] = render(rng, "Welcome", ["Fresh from the oven every morning."], 4).replace(
        "</body>", f'<ul>\n{links}<li><a href="/{variant}">{VARIANT_PAGES[variant]}</a></li>\n</ul>\n</body>')

    # Uploads in the morning. The entry in the cache is older than the upload and ends much later.
    uploads = {stale: rng.randint(4 * HOUR, 5 * HOUR)}
    for path in price_paths[1:]:
        uploads[path] = uploads[stale] + rng.choice([-1, 1]) * rng.randint(20, 900)
    previous_end = rng.randint(max(1800, uploads[stale] + 2400 - kept[stale]),
                               min(uploads[stale] - 900, 34200 - kept[stale]))

    requests, twins = create_requests(rng, price_paths, variant, parameters, missing, kept[variant])

    # Send the requests through the cache
    entries = {(stale,): (previous_end, old_sizes[stale], None)}
    cache_log, origin_log, last_old = [], [], 0
    for path, second in uploads.items():
        origin_log.append((second, OFFICE, f"PUT /upload/{path}.html HTTP/1.1", 204, 0, "-", "curl/8.14.1"))
    for second, client, agent, path, values, target, referrer, planted in sorted(requests, key=lambda item: item[0]):
        now = int(second)
        key = (path, *(values[name] for name in in_key)) if values else (path,)
        end, size, owner = entries.get(key, (None, None, None))
        fresh = end is not None and now <= end
        # One pair of customers is enough, and the last old price list must not coincide with the end of the lifetime.
        if fresh and not planted and ((values and owner != values[missing]) or (path == stale and end - now <= 3)):
            continue
        status, state = 200, "HIT"
        if path == "favicon.ico":
            status, state, size = 404, "MISS", NOT_FOUND
        elif not fresh:
            state = "EXPIRED" if end is not None or rng.random() < 0.7 else "MISS"
            if values:
                size = len(pages[f"{variant}/{'-'.join(values[name] for name in parameters)}"])
            elif path in uploads:
                size = len(pages[path]) if now >= uploads[path] else old_sizes[path]
            else:
                size = len(STYLE if path == "site.css" else pages["index"])
            entries[key] = (now + kept[path], size, values[missing] if values else None)
        cache_log.append((second, client, f"GET {target} HTTP/1.1", status, size, referrer, agent, state))
        if state != "HIT":
            origin_log.append((second, CACHE, f"GET {target} HTTP/1.0", status, size, referrer, agent))
        if path == stale and size == old_sizes[stale]:
            last_old = now

    def write(rows):
        text = []
        for second, client, request, status, size, referrer, agent, *state in sorted(rows):
            time = midnight + timedelta(seconds=int(second))
            text.append(f'{client} - - [{time:%d/%b/%Y:%H:%M:%S} +0000] "{request}" {status} {size} '
                        f'"{referrer}" "{agent}"{"".join(f" {item}" for item in state)}\n')
        return "".join(text)

    # Configuration
    cache_rules = {
        harmless: [f"proxy_cache_valid 200 {harmless_hours}h;"],
        stale: ["proxy_ignore_headers Cache-Control;", f"proxy_cache_valid 200 {stale_hours}h;"],
        short: ["proxy_ignore_headers Cache-Control;", f"proxy_cache_valid 200 {kept[short] // 60}m;"],
    }
    maps = "".join(
        f"    map $arg_{name} ${name} {{\n        default {PARAMETERS[name][0]};\n"
        + "".join(f"        {value} {value};\n" for value in PARAMETERS[name]) + "    }\n" for name in parameters)
    names = "-".join(f"${{{name}}}" for name in parameters)
    origin_rules = {path: [f'add_header Cache-Control "max-age={allowed[path]}";', f"try_files /{path}.html =404;"]
                    for path in price_paths}
    origin_rules["site.css"] = [f'add_header Cache-Control "max-age={allowed["site.css"]}";']
    origin_rules[variant] = [f'add_header Cache-Control "max-age={allowed[variant]}";',
                             f"try_files /{variant}/{names}.html =404;"]

    files = {
        "cache/nginx.conf": NGINX.format(body=CACHE_SERVER.format(
            key="$scheme://$host$uri" + "".join(f"|$arg_{name}" for name in in_key),
            locations="".join(location(path, "proxy_pass http://origin;", *cache_rules[path])
                              for path in sorted(cache_rules)))),
        "cache/access.log": write(cache_log),
        "origin/nginx.conf": NGINX.format(body=ORIGIN_SERVER.format(
            maps=maps, office=OFFICE,
            locations="".join(location(path, *origin_rules[path]) for path in sorted(origin_rules)))),
        "origin/access.log": write(origin_log),
        "origin/html/site.css": STYLE,
    }
    files |= {f"origin/html/{name}.html": page for name, page in pages.items()}
    answers = {
        "path": f"/{stale}",
        "parameter": missing,
        "customers": ", ".join(twins),
        "seconds": str(last_old - uploads[stale]),
    }
    return files, answers


def create_requests(rng, price_paths, variant, parameters, missing, lifetime):
    """Returns the requests of all customers, and the two customers who get the same variant."""
    addresses = [f"{net}.{host}" for net in ("192.0.2", "198.51.100", "203.0.113") for host in range(1, 255)]
    customers = {address: (rng.choice(BROWSERS), {name: rng.choice(PARAMETERS[name]) for name in parameters})
                 for address in rng.sample(addresses, 60)}
    first, second = twins = rng.sample(list(customers), 2)
    usual = customers[first][1]
    customers[second] = (customers[second][0], usual | {
        missing: rng.choice([value for value in PARAMETERS[missing] if value != usual[missing]])})

    requests, styled = [], set()

    def add(time, client, path, values=None, *, ref=None, referrer="-", planted=False):
        """Adds one request and returns its address, which is the referrer of the next one."""
        arguments = (values or {}) | ({"ref": ref} if ref else {})
        target = f"/{path}" + ("?" if arguments else "") + "&".join(f"{name}={arguments[name]}" for name in arguments)
        requests.append((time, client, customers[client][0], path, values, target, referrer, planted))
        return SITE + target

    planted_at = rng.uniform(6 * HOUR, 9 * HOUR)
    add(planted_at, first, variant, usual, planted=True)
    add(planted_at + rng.uniform(lifetime * 0.3, lifetime * 0.9), second, variant, customers[second][1], planted=True)

    visits = [rng.uniform(0, 4 * HOUR) if rng.random() < 0.2 else rng.uniform(4 * HOUR, END - 600)
              for _ in range(3600)]
    for time in sorted(visits):
        client = rng.choice(list(customers))
        referrer = "-"
        paths = rng.sample([*price_paths, variant, variant], rng.randint(1, 4))
        for path in [""] * (rng.random() < 0.4) + paths:
            ref = rng.choice(["newsletter", "flyer", "map"]) if path and rng.random() < 0.15 else None
            values = None
            if path == variant:
                values = dict(customers[client][1])
                if rng.random() < 0.25:
                    name = rng.choice(parameters)
                    values[name] = rng.choice(PARAMETERS[name])
                # Nobody else uses the entry of the two customers.
                if (abs(time - planted_at) <= 2 * lifetime + 5
                        and all(values[name] == usual[name] for name in parameters if name != missing)):
                    continue
            referrer = add(time, client, path, values, ref=ref, referrer=referrer)
            if client not in styled:
                styled.add(client)
                add(time + 0.3, client, "site.css", referrer=referrer)
                add(time + 0.5, client, "favicon.ico", referrer=referrer)
            time += rng.uniform(2, 40)
    return requests, twins
