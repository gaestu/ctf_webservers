"""Creates the folder of a Tomcat server and the matching answers from a seed.

The same seed always gives the same files and answers. The stack traces and
log messages in traces/ were written by Tomcat 10.1.
"""
import random
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).parent
BASE = "/srv/tomcat"
PROXY, MONITOR, DESK, BUILD = "10.40.0.3", "10.40.0.9", "10.40.0.21", "10.40.0.35"
DAY = 86400

APPS = ["shop", "stock", "roasting", "invoices", "vouchers", "tours", "machines", "subscriptions", "samples",
        "suppliers", "repairs", "training", "recipes", "delivery"]
PARENTS = ["wholesale", "office", "partner", "warehouse"]
CHILDREN = ["orders", "labels", "prices", "contracts", "forms", "reports"]
FOLDERS = ["/srv/applications", "/opt/kesselhaus", "/home/web/releases", "/var/lib/applications"]
NAMES = ["amira", "bruno", "celine", "dario", "edda", "farid", "greta", "hanno", "ilka", "joris", "katja", "levin"]
MACHINES = ["jenkins", "deploy", "release", "builder", "rollout", "publisher", "shipper", "courier"]
TEAMS = ["workshop", "basement", "engineering", "roastery"]
WORDS = ["arabica", "mokka", "crema", "kettle", "grinder", "filter", "saucer", "beans", "portafilter", "barista"]

# The exception at the end of each stack trace in traces/deploy-*.txt
CAUSES = {
    "mail": "java.net.UnknownHostException",
    "messages": "java.util.MissingResourceException",
    "payment": "java.net.URISyntaxException",
    "printer": "java.lang.IllegalArgumentException",
    "roaster": "java.net.ConnectException",
    "scale": "java.lang.NumberFormatException",
    "schedule": "java.time.DateTimeException",
    "stock": "java.nio.file.NoSuchFileException",
}
HOST_CONFIG = "org.apache.catalina.startup.HostConfig"
CONTEXT = "org.apache.catalina.core.StandardContext"
PROTOCOL = "org.apache.coyote.AbstractProtocol"


def fill(text, **values):
    for name, value in values.items():
        text = text.replace(f"@{name}@", str(value))
    return text


def trace(name, **values):
    return fill((HERE / "traces" / f"{name}.txt").read_text(), **values)


class Server:
    """Collects log entries and writes one file per log and day, as Tomcat does."""

    def __init__(self, rng):
        self.rng = rng
        self.start = datetime(2026, rng.randint(1, 12), rng.randint(1, 20))
        self.entries = []
        self.files = {}

    def time(self, second):
        # Whole milliseconds, so that no entry is rounded into the next second.
        return self.start + timedelta(milliseconds=int(second * 1000))

    def add(self, second, log, text):
        self.entries.append((self.time(second), len(self.entries), log, text))

    def log(self, second, source, message, *, level="INFO", thread="main", body="", log="catalina"):
        time = self.time(second)
        self.add(second, log, f"{time:%d-%b-%Y %H:%M:%S}.{time.microsecond // 1000:03} {level} [{thread}] "
                              f"{source} {message}\n{body}")

    def access(self, second, client, request, status, size, user="-"):
        self.add(second, "localhost_access_log", f'{client} - {user} [{self.time(second):%d/%b/%Y:%H:%M:%S} +0000] '
                                                 f'"{request} HTTP/1.1" {status} {size or "-"}\n')

    def write(self):
        logs = {}
        for time, _, log, text in sorted(self.entries):
            ending = "txt" if log == "localhost_access_log" else "log"
            logs.setdefault(f"{log}.{time:%Y-%m-%d}.{ending}", []).append(text)
            if log == "catalina":
                logs.setdefault("catalina.out", []).append(text)
        return {f"logs/{name}": "".join(texts) for name, texts in logs.items()}


def deploy(server, second, kind, name, *, thread="main", cause=None, docbase=None):
    """Deploys one application and returns the time afterwards. cause names a file in traces/."""
    method, text, path = {
        "xml": ("deployDescriptor", "deployment descriptor", f"{BASE}/conf/Catalina/localhost/{name}.xml"),
        "war": ("deployWAR", "web application archive", f"{BASE}/webapps/{name}.war"),
        "dir": ("deployDirectory", "web application directory", f"{BASE}/webapps/{name}"),
    }[kind]
    duration = server.rng.randint(6, 12) if docbase else server.rng.randint(180, 900)
    server.log(second, f"{HOST_CONFIG}.{method}", f"Deploying {text} [{path}]", thread=thread)
    failed = second + duration / 1000 - 0.003
    if docbase:
        server.log(failed, f"{HOST_CONFIG}.{method}", f"Error deploying {text} [{path}]", level="SEVERE",
                   thread=thread, body=trace("descriptor", docbase=docbase, hash=f"{server.rng.getrandbits(31):x}"))
    if cause:
        server.log(failed, f"{CONTEXT}.listenerStart", "Exception sending context initialized event to listener "
                   f"instance of class [example.kesselhaus.{name}.StartupListener]", level="SEVERE", thread=thread,
                   body=trace(f"deploy-{cause}", app=name), log="localhost")
        for message in ("One or more listeners failed to start. Full details will be found in the appropriate "
                        "container log file", f"Context [/{name}] startup failed due to previous errors"):
            server.log(failed, f"{CONTEXT}.startInternal", message, level="SEVERE", thread=thread)
    second += duration / 1000
    server.log(second, f"{HOST_CONFIG}.{method}",
               f"Deployment of {text} [{path}] has finished in [{duration}] ms", thread=thread)
    return second + 0.001


def start(server, second, ports, option, deployments):
    begin = second
    for line in trace("version", option=option).splitlines():
        server.log(second, "org.apache.catalina.startup.VersionLoggerListener.log", line)
        second += 0.001
    second += 0.4
    for port in ports:
        server.log(second, f"{PROTOCOL}.init", f'Initializing ProtocolHandler ["http-nio-{port}"]')
        second += 0.011
    loaded = second
    server.log(second, "org.apache.catalina.startup.Catalina.load",
               f"Server initialization in [{round((second - begin) * 1000)}] milliseconds")
    server.log(second + 0.05, "org.apache.catalina.core.StandardService.startInternal", "Starting service [Catalina]")
    server.log(second + 0.05, "org.apache.catalina.core.StandardEngine.startInternal",
               "Starting Servlet engine: [Apache Tomcat/10.1.63]")
    second += 0.06
    for kind, name, docbase in deployments:
        second = deploy(server, second, kind, name, docbase=docbase)
    for port in ports:
        server.log(second, f"{PROTOCOL}.start", f'Starting ProtocolHandler ["http-nio-{port}"]')
        second += 0.006
    server.log(second, "org.apache.catalina.startup.Catalina.start",
               f"Server startup in [{round((second - loaded) * 1000)}] milliseconds")


def stop(server, second, ports):
    server.log(second, "org.apache.catalina.core.StandardServer.await",
               "A valid shutdown command was received via the shutdown port. Stopping the Server instance.")
    for port in ports:
        server.log(second + 0.002, f"{PROTOCOL}.pause", f'Pausing ProtocolHandler ["http-nio-{port}"]')
    server.log(second + 0.004, "org.apache.catalina.core.StandardService.stopInternal", "Stopping service [Catalina]")
    for step, method, word in ((0.03, "stop", "Stopping"), (0.05, "destroy", "Destroying")):
        for port in ports:
            server.log(second + step, f"{PROTOCOL}.{method}", f'{word} ProtocolHandler ["http-nio-{port}"]')


def redeploy(server, second, name, cause=None):
    """Somebody replaced the WAR file while the server was running."""
    thread = f"Catalina-utility-{server.rng.randint(1, 2)}"
    server.log(second, f"{HOST_CONFIG}.undeploy", f"Undeploying context [/{name}]", thread=thread)
    deploy(server, second + 0.004, "war", name, thread=thread, cause=cause)


def page_error(server, second, name, problem, port):
    item = {"page-number": "1%204", "page-missing": str(server.rng.randint(9000, 9999))}[problem]
    server.access(second, PROXY, f"GET /{name}/page?id={item}", 500, 5021 if problem == "page-number" else 4866)
    body = trace(problem, app=name).replace('"x1"', '"1 4"')
    server.log(second, "org.apache.catalina.core.StandardWrapperValve.invoke",
               f"Servlet.service() for servlet [page] in context with path [/{name}] threw exception",
               level="SEVERE", thread=f"http-nio-{port}-exec-{server.rng.randint(1, 10)}", body=body, log="localhost")


def manager(server, second, user, page, status=200):
    """The pages of the manager application."""
    name = {"html": "HTMLManager", "text/list": "Manager"}[page]
    server.access(second, DESK if page == "html" else BUILD, f"GET /manager/{page}", status,
                  {200: 18233 if page == "html" else 402, 401: 2499}[status], user=user)
    if status == 200:
        server.log(second, "org.apache.catalina.core.ApplicationContext.log",
                   f"{name}: list: Listing contexts for virtual host 'localhost'",
                   thread=f"http-nio-8080-exec-{server.rng.randint(1, 10)}", log="manager")


def create(seed):
    """Returns (files, answers)."""
    rng = random.Random(f"coffee-machine:{seed}")
    server = Server(rng)

    apps = rng.sample(APPS, 10)
    wars, (described, moved, disabled, comment) = sorted(apps[:6]), apps[6:]
    failing, repaired, broken = rng.sample(wars, 3)
    parent, child = rng.choice(PARENTS), rng.choice(CHILDREN)
    folder, old_folder = rng.sample(FOLDERS, 2)
    first, twice, again, last = rng.sample(list(CAUSES), 4)
    old_port, port, option, retired, monitor = rng.sample(range(8081, 8100), 5)
    people, machines = rng.sample(NAMES, 5), rng.sample(MACHINES, 3)
    password = lambda: f"{rng.choice(WORDS)}-{rng.choice(WORDS)}-{rng.randint(10, 99)}"

    # Everything that happened, in seconds since the first day
    old_ports, ports = ["8080", str(monitor), str(old_port)], ["8080", str(monitor), str(port)]
    external = f"{parent}#{child}"
    internal = [("xml", described, None)]
    fixed = [("war", name, None) for name in [*wars, "ROOT"]] + [("dir", "manager", None)]
    first_start = rng.uniform(5.5, 6.5) * 3600
    start(server, first_start, old_ports, option,
          [*internal, ("xml", external, None), ("xml", moved, None), ("xml", disabled, None), *fixed])
    broken_at, working_at = 1 * DAY + rng.uniform(9, 12) * 3600, 1 * DAY + rng.uniform(13, 16) * 3600
    redeploy(server, broken_at, broken, cause=first)
    redeploy(server, working_at, broken)
    disabled_at = 2 * DAY + rng.uniform(10, 15) * 3600
    server.log(disabled_at, f"{HOST_CONFIG}.undeploy", f"Undeploying context [/{disabled}]",
               thread="Catalina-utility-1")
    restart = 3 * DAY + rng.uniform(5, 6) * 3600
    stop(server, restart, old_ports)
    start(server, restart + rng.uniform(20, 90), ports, option,
          [*internal, ("xml", external, None), ("xml", moved, f"{old_folder}/{moved}"), *fixed])
    twice_at = 4 * DAY + rng.uniform(8, 11) * 3600
    redeploy(server, twice_at, repaired, cause=twice)
    redeploy(server, twice_at + rng.uniform(600, 3000), repaired, cause=again)
    repaired_at = twice_at + rng.uniform(4000, 9000)
    redeploy(server, repaired_at, repaired)
    failed_at = 5 * DAY + rng.uniform(9, 15) * 3600
    redeploy(server, failed_at, failing, cause=last)
    redeploy(server, failed_at + rng.uniform(2000, 9000), rng.choice([broken, repaired]))

    # Visitors. An application answers with 404 while it is stopped.
    down = {broken: (broken_at, working_at), repaired: (twice_at, repaired_at), failing: (failed_at, 8 * DAY),
            moved: (restart, 8 * DAY), disabled: (disabled_at, 8 * DAY)}
    paths = {name: f"/{name}" for name in [*wars, described, moved, disabled]} | {external: f"/{parent}/{child}"}
    for _ in range(2600):
        second, name = rng.uniform(first_start + 60, 7 * DAY), rng.choice(list(paths))
        if abs(second - restart) < 120:
            continue
        begin, end = down.get(name, (0, 0))
        found = not begin <= second <= end
        server.access(second, PROXY, f"GET {paths[name]}/page?id={rng.randint(1, 4000)}", 200 if found else 404,
                      rng.randint(900, 9000) if found else 761)
    for minute in range(int(first_start // 60) + 2, 7 * 1440, 5):
        if abs(minute * 60 - restart) > 120:
            server.access(minute * 60 + 1.5, MONITOR, "GET /", 200, 214)

    # Errors on single pages are no failed deployments. The last one comes after the last deployment.
    for day in (0, 1, 2, 3, 4, 5, 6):
        for _ in range(rng.randint(1, 3)):
            second = day * DAY + rng.uniform(16, 23) * 3600
            problem = "page-missing" if last == "scale" else rng.choice(["page-missing", "page-number"])
            page_error(server, second, rng.choice([name for name in wars if name != failing]), problem,
                       old_port if second < restart else port)

    for day in range(7):
        manager(server, day * DAY + rng.uniform(8, 9) * 3600, people[0], "html")
        manager(server, day * DAY + 7 * 3600 + 12, machines[0], "text/list", 200 if day < 3 else 401)

    users = [
        f'<user username="{people[0]}" password="{password()}" groups="admins"/>',
        f'<user username="{people[1]}" password="{password()}" roles="manager-gui"/>',
        f'<user username="{people[2]}" password="{password()}" groups="office"/>',
        f'<user username="{machines[1]}" password="{password()}" roles="manager-status,manager-jmx"/>',
        f'<user username="{people[3]}" password="{password()}" groups="office" roles="manager-gui"/>',
    ]
    script_user = rng.choice([people[4], machines[2]])
    team = rng.choice(TEAMS)
    users.append(f'<user username="{script_user}" password="{password()}" groups="{rng.choice(["office,", ""])}{team}"/>')
    rng.shuffle(users)

    values = {"port": port, "option": option, "retired": retired, "monitor": monitor, "comment": comment,
              "group": team, "users": "".join(f"  {user}\n" for user in users), "gui_user": people[0],
              "gui_password": password(), "retired_user": machines[0], "retired_password": password()}
    base = HERE / "base"
    files = {str(path.relative_to(base)): fill(path.read_text(), **values)
             for path in sorted(base.rglob("*")) if path.is_file()}

    header = '<?xml version="1.0" encoding="UTF-8"?>\n'
    contexts = "conf/Catalina/localhost"
    files[f"{contexts}/{external}.xml"] = f'{header}<Context docBase="{folder}/{child}" />\n'
    files[f"{contexts}/{moved}.xml"] = f'{header}<Context docBase="{old_folder}/{moved}" />\n'
    files[f"{contexts}/{disabled}.xml.off"] = f'{header}<Context docBase="{folder}/{disabled}" />\n'
    files[f"{contexts}/{described}.xml"] = (
        f'{header}<Context sessionTimeout="20">\n'
        f'  <Environment name="currency" value="EUR" type="java.lang.String" override="false" />\n</Context>\n')
    for name in [*wars, described]:
        files[f"webapps/{name}/WEB-INF/web.xml"] = fill((HERE / "app-web.xml").read_text(), app=name,
                                                       title=name.capitalize())
    files |= server.write()

    answers = {
        "application": f"/{parent}/{child}",
        "port": str(port),
        "user": script_user,
        "failed": f"/{failing}",
        "cause": CAUSES[last],
    }
    return {f"tomcat/{name}": text for name, text in files.items()}, answers
