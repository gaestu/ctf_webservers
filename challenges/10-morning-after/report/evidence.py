"""Creates the copy of a web server after an incident and the matching answers from a seed.

The same seed always gives the same files and answers. All files are inert: PHP
files consist of a comment, and nothing is ever run.
"""
import base64
import gzip
import hashlib
import random
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

SITE, HOST, ROOT = "halcyon.example", "stage", "/var/www/halcyon"
ZONE = timezone(timedelta(hours=2))  # the server logs in local time, the file lists are in UTC
MINUTE, HOUR, DAY = 60, 3600, 86400

LIBRARY = {"auth": "Sign-in and sessions.", "cache": "Cache for rendered pages.", "calendar": "Dates of performances.",
           "database": "Database access.", "forms": "Checks form fields.", "image": "Scales images.",
           "locale": "Texts and languages.", "mailer": "Sends mails.", "media": "Stores uploaded media.",
           "pages": "Loads pages.", "router": "Maps addresses to pages.", "seating": "Seating plans.",
           "template": "Renders templates.", "tickets": "Ticket orders.", "users": "Accounts of the editors."}
ADMIN = {"index": "Overview.", "login": "Sign-in form.", "logout": "Ends the session.", "pages": "Edits pages.",
         "calendar": "Edits performances.", "orders": "Lists orders.", "media/index": "Lists media.",
         "media/upload": "Receives media."}
PAGES = {"index": 14210, "programme": 20874, "tickets": 11863, "press": 7340, "newsletter": 5122, "contact": 6031}
TEMPLATES = ["footer", "header", "home", "list", "mail", "menu", "order", "programme", "ticket"]
VENDOR = ["Encoder", "Matrix", "Renderer"]
ASSETS = {"css/site.css": 18422, "css/print.css": 2210, "js/site.js": 40318, "js/seating.js": 22954}
MOTIFS = ["poster", "rehearsal", "ensemble", "foyer", "stage", "costume", "premiere", "portrait"]
# Names for files that the intruder places next to the ones of the site.
HIDDEN = ["lib/session-store.php", "lib/cache-index.php", "lib/locale-data.php", "lib/image-meta.php",
          "lib/forms-legacy.php", "lib/router-map.php"]
SECOND = ["assets/js/loader.php", "templates/partial.php", "admin/media/thumb.php", "assets/css/theme.php",
          "admin/preview.php"]
CHANGED = [f"lib/{name}.php" for name in LIBRARY if name != "media"] + ["admin/login.php", "contact.php", "tickets.php"]
JOBS = ["sysstat-collect", "apt-compat-check", "fontcache", "logcheck-rotate", "mdadm-scan", "php-session-gc"]
STAFF = ["mira", "jonas", "elif", "tomas", "ines", "ruben", "nadja", "piet"]
GUESSES = ["admin", "root", "test", "oracle", "ubuntu", "ftpuser", "postgres", "git", "deploy", "www", "user", "pi"]
PROBES = ["/wp-login.php", "/xmlrpc.php", "/.env", "/administrator/index.php", "/uploads/up.php", "/vendor/test.php",
          "/phpinfo.php", "/backup.zip", "/admin/config.php", "/old/index.php", "/shell.php", "/.git/config"]
BROWSERS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:143.0) Gecko/20100101 Firefox/143.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.6 Safari/605.1.15",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.6 Mobile/15E148 Safari/604.1",
    "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Mobile Safari/537.36",
]


@dataclass
class File:
    content: bytes = b""
    modified: int = 0
    changed: int = 0
    owner: str = "root:root"
    mode: str = "-rw-r--r--"
    link: str = ""


def utc(time):
    return f"{datetime.fromtimestamp(time, timezone.utc):%Y-%m-%dT%H:%M:%SZ}"


def source(name, text, size):
    return (f"<?php\n/**\n * Footlight 5.3 - {name}\n * {text}\n *\n * Source code not included in this copy "
            f"(original size: {size} bytes).\n */\n").encode()


class Server:
    """The file system and the logs of the web server."""

    def __init__(self, rng):
        self.rng = rng
        self.files = {}
        self.before = {}
        self.access, self.errors = [], []
        self.system = {"auth.log": [], "syslog": [], "mail.log": []}
        self.session = rng.randint(1100, 1900)

    def put(self, path, content, modified, changed=None, owner="root:root", mode="-rw-r--r--"):
        content = content if isinstance(content, bytes) else content.encode()
        self.files[path] = File(content, int(modified), int(changed or modified), owner, mode)

    def symlink(self, path, target, time):
        self.files[path] = File(modified=int(time), changed=int(time), mode="lrwxrwxrwx", link=target)

    def snapshot(self):
        """Remembers the state before the incident."""
        self.before = {path: (hashlib.sha256(file.content).hexdigest(), len(file.content), file.modified)
                       for path, file in self.files.items() if not file.link}

    def request(self, time, client, agent, path, status, size, method="GET", referrer="-"):
        self.access.append((time, len(self.access), client, f"{method} {path} HTTP/1.1", status, size, referrer, agent))

    def error(self, time, module, client, text):
        self.errors.append((time, len(self.errors), module, client, text))

    def log(self, name, time, program, text, pid=None):
        pid = pid or self.rng.randint(1200, 98000)
        self.system[name].append((time, len(self.system[name]), program, pid, text))

    def sign_in(self, time, account, address, key=None, duration=600):
        """A session over SSH. Without a key, the account used a password."""
        pid, self.session = self.rng.randint(1200, 98000), self.session + self.rng.randint(1, 4)
        number, user_id = self.session, 1000 + STAFF.index(account)
        method = f"publickey for {account}" if key else f"password for {account}"
        proof = f": ED25519 {fingerprint(key)}" if key else ""
        self.log("auth.log", time, "sshd", f"Accepted {method} from {address} port "
                 f"{self.rng.randint(32768, 60999)} ssh2{proof}", pid)
        self.log("auth.log", time, "sshd",
                 f"pam_unix(sshd:session): session opened for user {account}(uid={user_id}) by (uid=0)", pid)
        self.log("auth.log", time, "systemd-logind", f"New session {number} of user {account}.", 702)
        self.log("auth.log", time + duration, "sshd", f"pam_unix(sshd:session): session closed for user {account}", pid)
        self.log("auth.log", time + duration, "systemd-logind",
                 f"Session {number} logged out. Waiting for processes to exit.", 702)
        self.log("auth.log", time + duration, "systemd-logind", f"Removed session {number}.", 702)

    def sudo(self, time, account, command, duration=1):
        user_id, pid = 1000 + STAFF.index(account), self.rng.randint(1200, 98000)
        self.log("auth.log", time, "sudo", f"{account:>8} : TTY=pts/0 ; PWD=/home/{account} ; USER=root ; "
                 f"COMMAND={command}", pid)
        self.log("auth.log", time, "sudo",
                 f"pam_unix(sudo:session): session opened for user root(uid=0) by {account}(uid={user_id})", pid)
        self.log("auth.log", time + duration, "sudo", "pam_unix(sudo:session): session closed for user root", pid)


def public_key(rng, comment):
    blob = b"\x00\x00\x00\x0bssh-ed25519\x00\x00\x00\x20" + rng.randbytes(32)
    return f"ssh-ed25519 {base64.b64encode(blob).decode()} {comment}\n"


def fingerprint(key):
    digest = hashlib.sha256(base64.b64decode(key.split()[1])).digest()
    return "SHA256:" + base64.b64encode(digest).decode().rstrip("=")


def build_system(server, installed, staff, keys):
    """The files that were there long before the incident."""
    rng = server.rng

    def etc(path, text):
        server.put(f"/etc/{path}", text, installed - rng.randint(0, 200 * DAY), installed + rng.randint(-900, 0))

    etc("hostname", f"{HOST}\n")
    etc("timezone", "Europe/Zurich\n")
    etc("hosts", f"127.0.0.1 localhost\n127.0.1.1 {HOST}.{SITE} {HOST}\n")
    etc("os-release", 'PRETTY_NAME="Ubuntu 22.04.5 LTS"\nNAME="Ubuntu"\nVERSION_ID="22.04"\nID=ubuntu\n')
    accounts = [("root", 0, 0, "/root", "/bin/bash"), ("daemon", 1, 1, "/usr/sbin", "/usr/sbin/nologin"),
                ("www-data", 33, 33, "/var/www", "/usr/sbin/nologin"), ("sshd", 106, 65534, "/run/sshd", "/usr/sbin/nologin"),
                ("postfix", 112, 118, "/var/spool/postfix", "/usr/sbin/nologin")]
    accounts += [(name, 1000 + index, 1000 + index, f"/home/{name}", "/bin/bash") for index, name in enumerate(STAFF)
                 if name in staff]
    etc("passwd", "".join(f"{name}:x:{user}:{group}:{name}:{home}:{shell}\n" for name, user, group, home, shell in accounts))
    etc("group", "".join(f"{name}:x:{group}:\n" for name, _, group, _, _ in accounts) + f"sudo:x:27:{','.join(staff)}\n")
    etc("ssh/sshd_config", "Include /etc/ssh/sshd_config.d/*.conf\nPermitRootLogin no\nPasswordAuthentication yes\n"
        "KbdInteractiveAuthentication no\nUsePAM yes\nX11Forwarding no\nSubsystem sftp /usr/lib/openssh/sftp-server\n")
    etc("crontab", "SHELL=/bin/sh\nPATH=/usr/local/sbin:/usr/local/bin:/sbin:/bin:/usr/sbin:/usr/bin\n\n"
        "17 *\t* * *\troot    cd / && run-parts --report /etc/cron.hourly\n"
        "25 6\t* * *\troot\ttest -x /usr/sbin/anacron || ( cd / && run-parts --report /etc/cron.daily )\n")
    etc("cron.d/footlight", f"# Publishes pages and sends the newsletter\n*/10 * * * * www-data /usr/bin/php {ROOT}/cron.php\n")
    etc("cron.d/foyer-display", "# Shows the programme on the display in the foyer\n"
        "@reboot www-data /usr/bin/php /var/www/halcyon/display.php\n")
    etc("cron.d/e2scrub_all", "30 3 * * 0 root test -e /run/systemd/system || SERVICE_MODE=1 /usr/lib/x86_64-linux-gnu/"
        "e2fsprogs/e2scrub_all_cron\n10 3 * * * root test -e /run/systemd/system || SERVICE_MODE=1 /sbin/e2scrub_all -A -r\n")
    etc("cron.d/php", "# Removes old PHP sessions\n09,39 *     * * *     root   [ -x /usr/lib/php/sessionclean ] && "
        "if [ ! -d /run/systemd/system ]; then /usr/lib/php/sessionclean; fi\n")
    etc("logrotate.d/apache2", "/var/log/apache2/*.log {\n\tdaily\n\tmissingok\n\trotate 14\n\tcompress\n\tdelaycompress\n"
        "\tnotifempty\n\tcreate 640 root adm\n\tsharedscripts\n}\n")
    etc("apache2/apache2.conf", "Timeout 300\nKeepAlive On\nUser ${APACHE_RUN_USER}\nGroup ${APACHE_RUN_GROUP}\n"
        "HostnameLookups Off\nErrorLog ${APACHE_LOG_DIR}/error.log\nLogLevel warn\n"
        "IncludeOptional mods-enabled/*.load\nIncludeOptional mods-enabled/*.conf\nInclude ports.conf\n"
        'LogFormat "%h %l %u %t \\"%r\\" %>s %O \\"%{Referer}i\\" \\"%{User-Agent}i\\"" combined\n'
        "IncludeOptional conf-enabled/*.conf\nIncludeOptional sites-enabled/*.conf\n")
    etc("apache2/sites-available/halcyon.conf", f"<VirtualHost *:80>\n\tServerName {SITE}\n\tDocumentRoot {ROOT}\n"
        "\tErrorLog ${APACHE_LOG_DIR}/error.log\n\tCustomLog ${APACHE_LOG_DIR}/access.log combined\n</VirtualHost>\n")
    server.symlink("/etc/apache2/sites-enabled/halcyon.conf", "../sites-available/halcyon.conf", installed)
    etc("systemd/system/ticket-printer.service", unit("Ticket printer at the box office", "/usr/local/bin/ticket-printer"))
    etc("systemd/system/lobby-audio.service", unit("Announcements in the lobby", "/usr/local/bin/lobby-audio"))
    server.symlink("/etc/systemd/system/multi-user.target.wants/ticket-printer.service",
                   "/etc/systemd/system/ticket-printer.service", installed)

    for name in staff:
        home = {"owner": f"{name}:{name}"}
        server.put(f"/home/{name}/.profile", "# ~/.profile: executed by the command interpreter for login shells.\n",
                   installed - 150 * DAY, installed, **home)
        server.put(f"/home/{name}/.ssh/authorized_keys", keys[name], installed + rng.randint(HOUR, 40 * HOUR),
                   mode="-rw-------", **home)
    server.put(f"/var/spool/cron/crontabs/{staff[1]}", crontab(installed + 2 * DAY, "30 4 * * 1 /home/"
               f"{staff[1]}/bin/orders-report\n"), installed + 2 * DAY, owner=f"{staff[1]}:crontab", mode="-rw-------")


def unit(description, command):
    return (f"[Unit]\nDescription={description}\nAfter=network.target\n\n[Service]\nUser=www-data\nExecStart={command}\n"
            "Restart=on-failure\n\n[Install]\nWantedBy=multi-user.target\n")


def crontab(time, line):
    installed = f"{datetime.fromtimestamp(time, ZONE):%a %b %e %H:%M:%S %Y}"
    return ("# DO NOT EDIT THIS FILE - edit the master and reinstall.\n"
            f"# (/tmp/crontab.Kw3xTa/crontab installed on {installed})\n"
            "# (Cron version -- $Id: crontab.c,v 2.13 1994/01/17 03:20:37 vixie Exp $)\n" + line)


def build_site(server, installed, released):
    rng = server.rng
    owner = {"owner": "www-data:www-data"}

    def site(name, content):
        server.put(f"{ROOT}/{name}", content, released + rng.randint(0, 4 * DAY), installed + rng.randint(0, 3), **owner)

    for folder, entries in (("lib/", LIBRARY), ("admin/", ADMIN)):
        for name, text in entries.items():
            site(f"{folder}{name}.php", source(f"{folder}{name}.php", text, rng.randint(900, 19000)))
    for name in list(PAGES) + ["cron", "display", "config"]:
        site(f"{name}.php", source(f"{name}.php", "Settings." if name == "config" else "Page.", rng.randint(500, 9000)))
    for name in TEMPLATES:
        site(f"templates/{name}.php", source(f"templates/{name}.php", "Template.", rng.randint(300, 4000)))
    for name in VENDOR:
        site(f"lib/vendor/qr/{name}.php", source(f"lib/vendor/qr/{name}.php", "QR codes 2.4.1.", rng.randint(900, 9000)))
    for name, size in ASSETS.items():
        site(f"assets/{name}", f"/* Footlight 5.3 - {name}, {size} bytes, shortened */\n")


def picture(rng):
    return b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x48\x00\x48\x00\x00" + rng.randbytes(rng.randint(300, 900)) + b"\xff\xd9"


def upload_name(rng, time):
    name = f"{rng.choice(MOTIFS)}-{rng.randint(100, 999)}"
    return f"uploads/{datetime.fromtimestamp(time, ZONE):%Y/%m}/{name}"


def upload_request(rng, time):
    return (f"/admin/media/upload.php?folder={datetime.fromtimestamp(time, ZONE):%Y/%m}"
            f"&ticket={rng.getrandbits(48):012x}")


def add_editor(server, time, client, agent, pictures):
    """An editor signs in and uploads pictures."""
    rng, admin = server.rng, f"http://{SITE}/admin/"
    server.request(time, client, agent, "/admin/login.php", 200, 2911)
    time += rng.randint(5, 20)
    if rng.random() < 0.3:
        server.request(time, client, agent, "/admin/login.php", 200, 3044, "POST", admin + "login.php")
        time += rng.randint(5, 20)
    server.request(time, client, agent, "/admin/login.php", 302, 610, "POST", admin + "login.php")
    server.request(time + 1, client, agent, "/admin/index.php", 200, 6820, referrer=admin + "login.php")
    for _ in range(pictures):
        time += rng.randint(20, 90)
        server.request(time, client, agent, "/admin/media/index.php", 200, rng.randint(8800, 9300), referrer=admin + "index.php")
        time += rng.randint(15, 60)
        path = upload_name(rng, time) + ".jpg"
        server.request(time, client, agent, upload_request(rng, time), 302, 588, "POST", admin + "media/index.php")
        server.put(f"{ROOT}/{path}", picture(rng), time, owner="www-data:www-data")
        server.request(time + 1, client, agent, f"/{path}", 200, rng.randint(90000, 400000), referrer=admin + "media/index.php")


def add_visitors(server, start, end, clients, crawler, probing):
    rng = server.rng
    images = [(path[len(ROOT):], file.modified) for path, file in server.files.items() if path.endswith(".jpg")]
    for day in range(start, end, DAY):
        for _ in range(520):
            time = day + int(rng.triangular(6 * HOUR, DAY - 1, 19 * HOUR))
            client, agent, referrer = rng.choice(clients), rng.choice(BROWSERS), "-"
            for _ in range(rng.randint(1, 5)):
                page = rng.choice(list(PAGES))
                path = "/" if page == "index" else f"/{page}.php"
                if page == "contact" and rng.random() < 0.3:
                    server.request(time, client, agent, path, 302, 590, "POST", f"http://{SITE}{path}")
                else:
                    server.request(time, client, agent, path, 200, PAGES[page] + rng.randint(-40, 40), referrer=referrer)
                referrer = f"http://{SITE}{path}"
                if rng.random() < 0.5:
                    asset = rng.choice(list(ASSETS))
                    server.request(time + 1, client, agent, f"/assets/{asset}", 200, ASSETS[asset] + 300, referrer=referrer)
                image, uploaded = rng.choice(images)
                if uploaded < time and rng.random() < 0.6:
                    server.request(time + 1, client, agent, image, 200, rng.randint(90000, 400000), referrer=referrer)
                if rng.random() < 0.01:
                    server.error(time, "php:warn", client, 'PHP Warning:  Undefined array key "lang" in '
                                 f"{ROOT}/lib/locale.php on line 48, referer: {referrer}")
                time += rng.randint(4, 150)
        for _ in range(350):
            page = rng.choice(list(PAGES))
            server.request(day + rng.randint(0, DAY - 1), crawler, "Mozilla/5.0 (compatible; LanternBot/2.1; "
                           "+https://lantern.example/bot)", f"/{page}.php", 200, PAGES[page] + rng.randint(-40, 40))
        for client in rng.sample(probing, 5):  # small probes, as every public server sees them
            time = day + rng.randint(0, DAY - HOUR)
            for path in rng.sample(PROBES, rng.randint(3, 9)):
                server.request(time, client, "Mozilla/5.0", path, 404, 436)
                if path.endswith(".php"):
                    server.error(time, "php:error", client, f"script '{ROOT}{path}' not found or unable to stat")
                time += rng.randint(1, 3)
            if rng.random() < 0.6:
                server.request(time, client, "Mozilla/5.0", "/admin/media/upload.php", 403, 439, "POST")


def add_system_logs(server, start, end, probing):
    rng = server.rng
    for day in range(start, end, DAY):
        for text in ("AH00163: Apache/2.4.52 (Ubuntu) configured -- resuming normal operations",
                     "AH00094: Command line: '/usr/sbin/apache2'"):
            server.error(day, "mpm_prefork:notice" if "AH00163" in text else "core:notice", None, text)
    for time in range(start, end, 10 * MINUTE):
        server.log("syslog", time + 1, "CRON", f"(www-data) CMD (/usr/bin/php {ROOT}/cron.php)")
    for time in range(start + 17 * MINUTE, end, HOUR):
        server.log("syslog", time + 1, "CRON", "(root) CMD (   cd / && run-parts --report /etc/cron.hourly)")
        pid = rng.randint(1200, 98000)
        server.log("auth.log", time + 1, "CRON", "pam_unix(cron:session): session opened for user root(uid=0) by (uid=0)", pid)
        server.log("auth.log", time + 1, "CRON", "pam_unix(cron:session): session closed for user root", pid)
    for day in range(start, end, DAY):
        for client in rng.sample(probing, 6):  # guessed passwords
            time = day + rng.randint(0, DAY - HOUR)
            for name in rng.choices(GUESSES, k=rng.randint(4, 25)):
                pid, port, known = rng.randint(1200, 98000), rng.randint(32768, 60999), name == "root"
                if not known:
                    server.log("auth.log", time, "sshd", f"Invalid user {name} from {client} port {port}", pid)
                server.log("auth.log", time + 2, "sshd", f"Failed password for {'' if known else 'invalid user '}{name} "
                           f"from {client} port {port} ssh2", pid)
                server.log("auth.log", time + 3, "sshd", f"Connection closed by {'authenticating' if known else 'invalid'} "
                           f"user {name} {client} port {port} [preauth]", pid)
                time += rng.randint(4, 30)
        for _ in range(12):
            add_mail(server, day + rng.randint(9 * HOUR, 22 * HOUR), end, "box-office", "post.example")


def add_mail(server, time, end, recipient, domain):
    rng = server.rng
    queue, size = f"{rng.getrandbits(40):010X}", rng.randint(900, 5200)
    if time + 3 >= end:
        return
    server.log("mail.log", time, "postfix/pickup", f"{queue}: uid=33 from=<www-data>", 2000 + time // HOUR % 9000)
    server.log("mail.log", time, "postfix/cleanup", f"{queue}: message-id=<{rng.getrandbits(56):014x}@{HOST}.{SITE}>")
    server.log("mail.log", time, "postfix/qmgr", f"{queue}: from=<www-data@{HOST}.{SITE}>, size={size}, nrcpt=1 (queue active)", 988)
    server.log("mail.log", time + 1, "postfix/smtp", f"{queue}: to=<{recipient}@{domain}>, relay=mx.{domain}[192.0.2.25]:25, "
               f"delay=1.2, delays=0.02/0.01/0.5/0.67, dsn=2.0.0, status=sent (250 2.0.0 Ok: queued as {rng.getrandbits(40):010X})")
    server.log("mail.log", time + 1, "postfix/qmgr", f"{queue}: removed", 988)


def add_changes(server, start, staff, keys, addresses, installed):
    """Ordinary work of the staff between the old file list and the incident."""
    rng = server.rng
    admin, other, _ = staff
    web = {"owner": "www-data:www-data"}

    time = start + 9 * HOUR + rng.randint(0, HOUR)
    server.sign_in(time, admin, addresses[admin], keys[admin], 3000)
    for name in VENDOR:  # a new release keeps its own, older file times
        server.put(f"{ROOT}/lib/vendor/qr/{name}.php", source(f"lib/vendor/qr/{name}.php", "QR codes 2.4.2.", rng.randint(900, 9000)),
                   installed + rng.randint(5 * DAY, 20 * DAY), time + 400, **web)
    server.sudo(time + 900, admin, "/usr/bin/tee /etc/cron.d/ticket-export")
    server.put("/etc/cron.d/ticket-export", f"# Orders for the accounts office\n15 5 * * * www-data /usr/bin/php {ROOT}/export.php\n", time + 900)
    server.put(f"{ROOT}/export.php", source("export.php", "Exports orders.", rng.randint(900, 4000)), time + 1100, **web)
    server.sudo(time + 1500, admin, "/usr/bin/tee /etc/systemd/system/seat-sync.service")
    server.sudo(time + 1560, admin, "/usr/bin/systemctl enable seat-sync.service")
    server.put("/etc/systemd/system/seat-sync.service", unit("Sends the seating plan to the box office",
               f"/usr/bin/php {ROOT}/seat-sync.php"), time + 1500)
    server.symlink("/etc/systemd/system/multi-user.target.wants/seat-sync.service", "/etc/systemd/system/seat-sync.service", time + 1560)
    server.put(f"{ROOT}/seat-sync.php", source("seat-sync.php", "Sends the seating plan.", rng.randint(900, 4000)), time + 1700, **web)

    time = start + DAY + 10 * HOUR + rng.randint(0, 2 * HOUR)
    server.sign_in(time, other, addresses[other], keys[other], 2400)
    new = public_key(rng, f"{other}@tablet")
    server.put(f"/home/{other}/.ssh/authorized_keys", keys[other] + new, time + 300, owner=f"{other}:{other}", mode="-rw-------")
    server.put(f"/var/spool/cron/crontabs/{other}", crontab(time + 700, f"45 4 * * 1 /home/{other}/bin/orders-report\n"),
               time + 700, owner=f"{other}:crontab", mode="-rw-------")
    server.log("syslog", time + 700, "crontab", f"({other}) REPLACE ({other})")
    for name in ("config.php", "templates/home.php", "templates/menu.php"):
        time += rng.randint(200, 500)
        server.put(f"{ROOT}/{name}", source(name, "Settings." if name == "config.php" else "Template.", rng.randint(300, 4000)), time, **web)


def create(seed):
    """Returns (files, answers). The files are File objects with their path as key."""
    rng = random.Random(f"morning-after:{seed}")
    server = Server(rng)

    day = int(datetime(2026, rng.randint(5, 9), rng.randint(6, 27), tzinfo=ZONE).timestamp())  # day of the incident
    start, end = day - 4 * DAY, day + DAY + 7 * HOUR + rng.randint(0, 50) * MINUTE
    installed, released = day - rng.randint(80 * DAY, 100 * DAY), day - rng.randint(150 * DAY, 200 * DAY)

    addresses = [f"{net}.{host}" for net in ("192.0.2", "198.51.100", "203.0.113") for host in range(30, 255)]
    rng.shuffle(addresses)
    web_client, first_login, later_login, crawler, travel = addresses[:5]
    probing, visitors, editors = addresses[5:25], addresses[40:460], addresses[460:463]
    staff = rng.sample(STAFF, 3)
    admin, other, victim = staff
    homes = dict(zip(staff, addresses[30:33]))
    keys = {name: public_key(rng, f"{name}@laptop") for name in staff}

    build_system(server, installed, staff, keys)
    build_site(server, installed, released)
    for _ in range(40):
        time = installed + rng.randint(DAY, 65 * DAY)
        server.put(f"{ROOT}/{upload_name(rng, time)}.jpg", picture(rng), time, owner="www-data:www-data")
    server.snapshot()
    snapshot_time = start - 4 * HOUR

    # Ordinary days
    add_changes(server, start, staff, keys, homes, installed)
    for index in range(6):  # the last day ends in the morning
        for client in editors:
            if index < 5 or client == editors[0]:
                time = start + index * DAY + (6 * HOUR if index == 5 else rng.randint(9 * HOUR, 17 * HOUR))
                add_editor(server, time, client, BROWSERS[editors.index(client)], rng.randint(1, 3))
        if index < 5:
            for name in staff:
                server.sign_in(start + index * DAY + rng.randint(13 * HOUR, 18 * HOUR), name, homes[name], keys[name], rng.randint(200, 3000))
            server.sign_in(start + index * DAY + rng.randint(19 * HOUR, 20 * HOUR), admin, travel, None, rng.randint(200, 900))

    # The first file
    first_time = day + 19 * HOUR + rng.randint(0, 90 * MINUTE)
    agent = rng.choice(BROWSERS)
    time = first_time - rng.randint(300, 600)
    for path, status, size in (("/", 200, 14210), ("/admin/", 302, 590), ("/admin/login.php", 200, 2911)):
        server.request(time, web_client, agent, path, status, size)
        time += rng.randint(3, 20)
    for _ in range(rng.randint(2, 5)):
        server.request(time, web_client, agent, "/admin/login.php", 200, 3044, "POST", f"http://{SITE}/admin/login.php")
        time += rng.randint(5, 15)
    first = upload_name(rng, first_time) + ".phtml"
    request = upload_request(rng, first_time)
    server.request(first_time, web_client, agent, request, 302, 588, "POST")
    empty = b"<?php\n/* Source code not included in this copy. */\n"
    web = {"owner": "www-data:www-data"}
    server.put(f"{ROOT}/{first}", empty, first_time, **web)
    time = first_time + rng.randint(5, 30)
    for _ in range(rng.randint(5, 12)):
        server.request(time, web_client, agent, f"/{first}", 200, rng.randint(180, 4000), rng.choice(["GET", "POST"]))
        time += rng.randint(5, 60)
    # Editors also work in the evening
    for offset in (-rng.randint(1500, 3000), rng.randint(100, 900)):
        add_editor(server, first_time + offset, editors[1], BROWSERS[1], 2)

    # Two more files with older file times, and a changed file with its old time
    hidden, second = rng.choice(HIDDEN), rng.choice(SECOND)
    time = first_time + rng.randint(700, 1100)
    server.put(f"{ROOT}/{second}", empty, start + rng.randint(2 * DAY, 3 * DAY), time, **web)
    time += rng.randint(100, 300)
    sibling = server.files[f"{ROOT}/lib/{rng.choice(list(LIBRARY))}.php"]
    server.put(f"{ROOT}/{hidden}", source(hidden, "Helper.", rng.randint(900, 9000)), sibling.modified, time, **web)
    time += rng.randint(100, 300)
    changed = rng.choice(CHANGED)
    text = LIBRARY.get(changed[4:-4]) or ADMIN.get(changed[6:-4]) or "Page."
    original = server.files[f"{ROOT}/{changed}"]
    content = original.content
    while content == original.content:
        content = source(changed, text, rng.randint(900, 19000))
    server.put(f"{ROOT}/{changed}", content, original.modified, time, **web)

    # Somebody from the staff repairs the owner of the files, which renews all change times below lib/
    server.sign_in(time - 200, other, homes[other], keys[other], 900)
    time += rng.randint(60, 300)
    server.sudo(time, other, f"/usr/bin/chown -R www-data:www-data {ROOT}/lib")
    for path, file in server.files.items():
        if path.startswith(f"{ROOT}/lib/"):
            file.changed = time

    # Sign-ins of the intruder
    login = time + rng.randint(900, 1800)
    for index in range(rng.randint(1, 3)):
        server.log("auth.log", login - 20 + index * 5, "sshd", f"Failed password for {victim} from {first_login} "
                   f"port {rng.randint(32768, 60999)} ssh2")
    server.sign_in(login, victim, first_login, None, 1700)
    new_key = public_key(rng, f"{victim}@desktop")
    server.put(f"/home/{victim}/.ssh/authorized_keys", keys[victim] + new_key, login + rng.randint(100, 300),
               owner=f"{victim}:{victim}", mode="-rw-------")
    time = login + rng.randint(500, 900)
    job, command = rng.choice(JOBS), f"/usr/bin/php {ROOT}/{hidden}"
    way = rng.choice(["cron.d", "crontab", "systemd"])
    if way == "crontab":
        restart = f"/var/spool/cron/crontabs/{victim}"
        server.put(restart, crontab(time, f"@reboot {command}\n"), time, owner=f"{victim}:crontab", mode="-rw-------")
        server.log("syslog", time, "crontab", f"({victim}) REPLACE ({victim})")
    else:
        server.sudo(time - 60, victim, "/bin/bash", 700)
        if way == "cron.d":
            restart = f"/etc/cron.d/{job}"
            server.put(restart, f"@reboot www-data {command}\n", server.files["/etc/cron.d/e2scrub_all"].modified, time)
        else:
            restart = f"/etc/systemd/system/{job}.service"
            server.put(restart, unit(job.replace("-", " ").capitalize(), command),
                       server.files["/etc/systemd/system/ticket-printer.service"].modified, time)
            server.symlink(f"/etc/systemd/system/multi-user.target.wants/{job}.service", restart, time + 20)
    night = day + DAY
    server.sign_in(night + rng.randint(HOUR, 2 * HOUR), victim, later_login, new_key, 900)
    server.sign_in(night + rng.randint(4 * HOUR, 5 * HOUR), victim, later_login, new_key, 400)

    # Strange mails, and an ordinary update in the early morning
    for _ in range(rng.randint(90, 160)):
        add_mail(server, night + rng.randint(2 * HOUR, 6 * HOUR), end, f"info{rng.randint(10, 9999)}", "letters.example")
    for _ in range(rng.randint(8, 14)):
        server.request(night + rng.randint(2 * HOUR, 6 * HOUR), later_login, "Mozilla/5.0", f"/{rng.choice([hidden, second])}",
                       200, rng.randint(180, 400), "POST")
    update = night + 6 * HOUR + rng.randint(5, 25) * MINUTE
    server.put("/etc/cron.d/php", server.files["/etc/cron.d/php"].content + b"# Used on systems without systemd only\n",
               installed + rng.randint(25 * DAY, 35 * DAY), update)
    local = f"{datetime.fromtimestamp(update, ZONE):%Y-%m-%d %H:%M:%S}"
    dpkg = "".join(f"{local} {line}\n" for line in (
        "startup archives unpack", "upgrade php-common:all 2:92ubuntu1 2:92ubuntu1.1", "status half-configured php-common:all 2:92ubuntu1",
        "status unpacked php-common:all 2:92ubuntu1.1", "startup packages configure",
        "configure php-common:all 2:92ubuntu1.1 <none>", "status installed php-common:all 2:92ubuntu1.1"))

    add_visitors(server, start, end, visitors, crawler, probing)
    add_system_logs(server, start, end, probing)
    write_logs(server, start, end, dpkg, update)

    answers = {
        "file": f"{ROOT}/{first}",
        "time": utc(first_time)[11:19],
        "changed": f"{ROOT}/{changed}",
        "restart": restart,
        "login": f"{victim}@{first_login}",
        "request": f"POST {request} HTTP/1.1",
    }
    files = {f"server{path}": file for path, file in server.files.items()}
    before = "# sha256 size modified(UTC) path\n" + "".join(
        f"{digest} {size:>6} {utc(modified)} {path}\n" for path, (digest, size, modified) in sorted(server.before.items()))
    after = "# mode owner:group size modified(UTC) changed(UTC) path\n" + "".join(
        f"{file.mode} {file.owner:<17} {len(file.link or file.content):>7} {utc(file.modified)} {utc(file.changed)} "
        f"{path}{' -> ' + file.link if file.link else ''}\n" for path, file in sorted(server.files.items()))
    files["filelist-before.txt"] = File(before.encode(), snapshot_time)
    files["filelist-after.txt"] = File(after.encode(), end)
    return files, answers


def write_logs(server, start, end, dpkg, update):
    """Writes the logs in the formats of Apache, sshd, cron and Postfix."""
    rng = server.rng
    logs = {"owner": "root:adm", "mode": "-rw-r-----"}
    for name, entries in (("access", server.access), ("error", server.errors)):
        days = {index: [] for index in range(6)}
        for time, _, *entry in sorted(entries, key=lambda entry: entry[:2]):
            if time >= end:
                continue
            local = datetime.fromtimestamp(time, ZONE)
            if name == "access":
                client, request, status, size, referrer, agent = entry
                line = f'{client} - - [{local:%d/%b/%Y:%H:%M:%S} +0200] "{request}" {status} {size} "{referrer}" "{agent}"\n'
            else:
                module, client, text = entry
                micro = rng.randint(0, 999999)
                origin = (f"[pid {rng.randint(900, 90000)}] [client {client}:{rng.randint(32768, 60999)}]" if client
                          else "[pid 812]")
                line = f"[{local:%a %b %d %H:%M:%S}.{micro:06d} {local:%Y}] [{module}] {origin} {text}\n"
            days[(time - start) // DAY].append(line)
        for index, lines in days.items():
            content, age = "".join(lines).encode(), 5 - index
            closed = min(start + (index + 1) * DAY, end)
            if age >= 2:
                content = gzip.compress(content, mtime=0)
            server.put(f"/var/log/apache2/{name}.log" + ("" if age == 0 else f".{age}" if age == 1 else f".{age}.gz"),
                       content, closed, **logs)
    for name, entries in server.system.items():
        text = "".join(f"{datetime.fromtimestamp(time, ZONE):%b %e %H:%M:%S} {HOST} {program}[{pid}]: {text}\n"
                       for time, _, program, pid, text in sorted(entries) if time < end)
        server.put(f"/var/log/{name}", text, end, owner="syslog:adm", mode="-rw-r-----")
    server.put("/var/log/dpkg.log", dpkg, update)
