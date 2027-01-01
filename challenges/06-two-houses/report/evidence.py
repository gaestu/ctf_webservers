"""Creates the configuration of two web servers, their pages and the matching answers from a seed.

The same seed always gives the same files and answers.
"""
import random
from pathlib import PurePosixPath as Link  # a file with this type becomes a symbolic link

HOUSES = ["heron", "orchard", "lantern", "juniper", "harbour", "meadow", "falcon", "willow", "granite", "thistle",
          "copper", "maple"]
SITES = {"booking": "Book a room", "breakfast": "Breakfast", "cellar": "Wine cellar", "events": "Events",
         "garden": "Garden", "library": "Library", "parking": "Parking", "photos": "Photos", "spa": "Spa",
         "tours": "Day trips", "vouchers": "Vouchers", "wifi": "Guest network"}
ROOMS = ["attic", "balcony", "blue-room", "corner-room", "garden-room", "suite", "tower-room"]

NGINX_CONF = """user www-data;
worker_processes 2;
pid /run/nginx.pid;
error_log /var/log/nginx/error.log;
include /etc/nginx/modules-enabled/*.conf;

events {
	worker_connections 768;
}

http {
	sendfile on;
	tcp_nopush on;
	types_hash_max_size 2048;
	server_tokens off;
	server_names_hash_bucket_size 64;

	include /etc/nginx/mime.types;
	default_type application/octet-stream;

	access_log /var/log/nginx/access.log;
	gzip on;

	include /etc/nginx/conf.d/*.conf;
	include /etc/nginx/sites-enabled/*;
}
"""

# Rules in the virtual hosts, by the module they need.
RULES = {
    "headers": ['Header always set X-Frame-Options "DENY"', 'Header always set Referrer-Policy "same-origin"'],
    "expires": ["ExpiresActive On", 'ExpiresByType text/html "access plus 1 hour"'],
    "rewrite": ["RewriteEngine On", 'RewriteRule "^/welcome$" "/index.html" [R=302,L]'],
    "substitute": ["AddOutputFilterByType SUBSTITUTE text/html", 'Substitute "s|Reception|Front desk|i"'],
    "ratelimit": ["SetOutputFilter RATE_LIMIT", "SetEnv rate-limit 400"],
    "speling": ["CheckSpelling On"],
    "usertrack": ["CookieTracking On", "CookieName visitor"],
}
MODULES = ["access_compat", "alias", "auth_basic", "authn_core", "authn_file", "authz_core", "authz_host",
           "authz_user", "autoindex", "deflate", "dir", "env", "filter", "mime", "mpm_event", "negotiation",
           "reqtimeout", "setenvif"]
MODULES_WITH_CONF = ["alias", "autoindex", "deflate", "dir", "mime", "mpm_event", "negotiation", "reqtimeout",
                     "setenvif"]


def page(house, site, year):
    return (f"<!doctype html>\n<html lang=\"en\">\n<title>{SITES[site]} - {house.title()} House</title>\n"
            f"<h1>{SITES[site]}</h1>\n<p>Welcome to {house.title()} House. Reception is open from 7:00 to 22:00.</p>\n"
            f"<p>Prices and times for {year}.</p>\n</html>\n")


def picture(title, number):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="480" height="320">\n'
            f'  <rect width="480" height="320" fill="#{number:06x}"/>\n'
            f'  <text x="20" y="300">{title}, picture {number % 9000 + 1000}</text>\n</svg>\n')


def server_block(name, host, listen, body):
    return (f"server {{\n\tlisten {listen};\n\tserver_name {host};\n\n\troot /srv/www/{name};\n"
            f"\tindex index.html;\n\n{body}}}\n")


PLAIN = "\tlocation / {\n\t\ttry_files $uri $uri/ =404;\n\t}\n"


def picture_site(rng, name):
    """Several locations match the address of one picture. Returns (snippet, address, directories, answer)."""
    area, room, part = rng.choice(["gallery", "images", "pictures"]), rng.choice(ROOMS), rng.choice(["rooms", "house"])
    store, media, cache = rng.sample(["/srv/archive", "/srv/media", "/srv/shared", "/srv/export", "/srv/library"], 3)
    year = rng.randint(2021, 2024)
    winner = rng.choice(["regex", "marked", "prefix"])
    endings = "css|js|woff2" if winner == "prefix" else "svg|png|webp"
    modifier = "^~ " if winner == "marked" else ""

    if rng.random() < 0.5:
        long_rule, long_directory = f"alias {media}/{part}-{year}/;", f"{media}/{part}-{year}"
    else:
        long_rule, long_directory = f"root {media}/{year};", f"{media}/{year}/{area}/{part}"
    locations = [
        PLAIN,
        f"\tlocation /{area}/ {{\n\t\talias {store}/{area}/;\n\t}}\n",
        f"\tlocation {modifier}/{area}/{part}/ {{\n\t\t{long_rule}\n\t}}\n",
        f"\tlocation ~* \\.({endings})$ {{\n\t\troot {cache}/static;\n\t\texpires 7d;\n\t}}\n",
    ]
    rng.shuffle(locations)
    directories = [f"/srv/www/{name}/{area}/{part}", f"{store}/{area}/{part}", long_directory,
                   f"{cache}/static/{area}/{part}"]
    answer = directories[3] if winner == "regex" else long_directory
    return "\n".join(locations), f"/{area}/{part}/{room}.svg", directories, answer


def create_nginx(rng, house):
    """Returns (configuration, pages, unknown host, picture address, picture directory)."""
    active = sorted(rng.sample(list(SITES), 8))
    disabled = active.pop(rng.randrange(8))
    early = active.pop(rng.randrange(2, 7))  # loaded from conf.d, before sites-enabled
    gallery, default, internal = rng.sample(active[1:], 3)
    marked = rng.random() < 0.5
    unknown = default if marked else early

    files, pages = {"nginx/nginx.conf": NGINX_CONF}, {}
    for name in [*active, early, disabled]:
        host, listen, body = f"{name}.{house}.example", "80", PLAIN
        if name == disabled or (name == default and marked):
            listen = "80 default_server"
        if name == internal:
            listen += ";\n\tlisten 8080 default_server"
        if name == gallery:
            snippet, address, directories, answer = picture_site(rng, name)
            files[f"nginx/snippets/{name}-locations.conf"] = snippet
            body = f"\tinclude snippets/{name}-locations.conf;\n"
            title = address.split("/")[-1].removesuffix(".svg").replace("-", " ").capitalize()
            for directory, number in zip(directories, rng.sample(range(0x404040, 0xC0C0C0), len(directories))):
                pages[f"{directory}/{address.split('/')[-1]}"] = picture(title, number)
        pages[f"/srv/www/{name}/index.html"] = page(house, name, 2026)
        block = server_block(name, host, listen, body)
        if name == early:
            files[f"nginx/conf.d/{name}.conf"] = block
        else:
            files[f"nginx/sites-available/{name}"] = block
            if name != disabled:
                files[f"nginx/sites-enabled/{name}"] = Link(f"../sites-available/{name}")
    url = f"http://{gallery}.{house}.example{address}"
    return files, pages, f"{unknown}.{house}.example", url, answer


def virtual_host(host, root, lines, comment=""):
    body = "".join(f"\t{line}\n" if line else "\n" for line in lines)
    return (f"<VirtualHost *:80>\n\tServerName {host}\n\tServerAdmin webmaster@{host.split('.', 1)[1]}\n{comment}"
            f"\tDocumentRoot {root}\n\n{body}\tErrorLog ${{APACHE_LOG_DIR}}/error.log\n"
            "\tCustomLog ${APACHE_LOG_DIR}/access.log combined\n</VirtualHost>\n")


def create_apache(rng, house):
    """Returns (configuration, pages, host with the old root, missing module)."""
    names = rng.sample(list(SITES), 8)
    old, partner, commented, aliased, disabled = names[:5]  # partner shares a file with the old one
    used = rng.sample(list(RULES), 6)
    missing, unused = used[:2]  # unused is only needed by the disabled site
    enabled = [name for name in names if name != disabled]
    rules = dict(zip(rng.sample(enabled, 5), [missing, *used[2:]])) | {disabled: unused}

    files, pages, hosts = {}, {}, {}
    for name in names:
        root = f"/var/www/{name}" if name in (old, disabled) else f"/srv/www/{name}"
        comment, lines = "", []
        if name == commented:
            comment = f"\t#DocumentRoot /var/www/{name}\n"
        if name == aliased:
            lines += [f"Alias /{rng.choice(['archive', 'press', 'downloads'])}/ /var/www/files/", ""]
        if name in rules:
            module = rules[name]
            test = rng.choice([f"mod_{module}.c", f"{module}_module"])
            lines += [f"<IfModule {test}>", *(f"\t{rule}" for rule in RULES[module]), "</IfModule>", ""]
        hosts[name] = virtual_host(f"{name}.{house}.example", root, lines, comment)
        pages[f"{root}/index.html"] = page(house, name, rng.randint(2017, 2020) if name == old else 2026)
    pages["/var/www/files/index.html"] = page(house, aliased, 2026)
    pages["/srv/www/default/index.html"] = "<!doctype html>\n<title>No site here</title>\n<h1>No site here</h1>\n"

    hosts[partner] += "\n" + hosts.pop(old)
    hosts["000-default"] = virtual_host(f"apache.{house}.example", "/srv/www/default", [])
    for name, text in hosts.items():
        files[f"apache2/sites-available/{name}.conf"] = text
        if name != disabled:
            files[f"apache2/sites-enabled/{name}.conf"] = Link(f"../sites-available/{name}.conf")

    for module in [*MODULES, *used[2:]]:
        files[f"apache2/mods-enabled/{module}.load"] = Link(f"../mods-available/{module}.load")
    for module in MODULES_WITH_CONF:
        files[f"apache2/mods-enabled/{module}.conf"] = Link(f"../mods-available/{module}.conf")

    files["apache2/ports.conf"] = "Listen 80\n"
    files["apache2/conf-available/sites.conf"] = (
        "<Directory /srv/www/>\n\tOptions FollowSymLinks\n\tAllowOverride None\n\tRequire all granted\n</Directory>\n")
    for name in ("charset", "security", "sites"):
        files[f"apache2/conf-enabled/{name}.conf"] = Link(f"../conf-available/{name}.conf")
    return files, pages, f"{old}.{house}.example", f"{missing}_module"


def build(seed):
    """Returns (files, answers, address of the picture in the second question)."""
    rng = random.Random(f"two-houses:{seed}")
    first, second = rng.sample(HOUSES, 2)
    nginx, nginx_pages, unknown, url, directory = create_nginx(rng, first)
    apache, apache_pages, old, module = create_apache(rng, second)
    files = {f"config/{name}": content for name, content in (nginx | apache).items()}
    files |= {f"pages/nginx{path}": text for path, text in nginx_pages.items()}
    files |= {f"pages/apache{path}": text for path, text in apache_pages.items()}
    return files, {"unknown": unknown, "directory": directory, "old": old, "module": module}, url


def create(seed):
    """Returns (files, answers). Participants only see the files below config/."""
    return build(seed)[:2]
