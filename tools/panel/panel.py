#!/usr/bin/env python3
"""Control panel for the challenges on this computer and on Vultr servers.

Started by "./ctf.sh panel". It only listens on 127.0.0.1. Servers are created
with the Vultr API and controlled over SSH. Needs Python 3.11 or newer.
"""
import ipaddress
import json
import os
import queue
import re
import shlex
import subprocess
import sys
import threading
import time
import traceback
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import vultr
from vultr import ApiError

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
DATA = ROOT / "gateway/generated/panel"  # ignored by Git: SSH key and known servers
REMOTE = "/opt/ctf"
SETUP = ROOT / "deploy/vultr-setup.sh"
PORT = int(os.environ.get("CTF_PANEL_PORT", "8100"))
KEY = os.environ.get("CTF_VULTR_KEY", "")
ADDRESS_SERVICE = os.environ.get("CTF_ADDRESS_URL", "https://api.ipify.org")
SSH = os.environ.get("CTF_PANEL_SSH", "ssh")

ACTIONS = {"up": "Start", "down": "Stop", "reset": "Reset", "rotate": "New flags"}
CHALLENGE = re.compile(r"\d\d-[a-z][a-z0-9]*(-[a-z0-9]+)*")
STATIC = {"/": ("index.html", "text/html"), "/panel.js": ("panel.js", "text/javascript"),
          "/panel.css": ("panel.css", "text/css")}


class UserError(Exception):
    """A problem whose text is shown in the browser."""


# ---- Running commands -------------------------------------------------------

def ssh_key():
    """Creates the SSH key of the panel on first use and returns the public part."""
    DATA.mkdir(parents=True, exist_ok=True, mode=0o700)
    if not (DATA / "id_ed25519").exists():
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "ctf-panel", "-f",
                        str(DATA / "id_ed25519")], check=True)
    return (DATA / "id_ed25519.pub").read_text()


class Target:
    """An installation of this repository: this computer or a server."""

    def __init__(self, server_id):
        self.id, self.local = server_id, server_id == "local"
        self.root = str(ROOT) if self.local else REMOTE
        if self.local:
            return
        address = vultr.server(KEY, server_id)["main_ip"]
        if ipaddress.ip_address(address).is_unspecified:
            raise UserError("The server has no address yet.")
        ssh_key()
        self.ssh = [SSH, "-F", "/dev/null", "-i", str(DATA / "id_ed25519"), "-o", "IdentitiesOnly=yes",
                    "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", "-o", "ServerAliveInterval=15",
                    "-o", "StrictHostKeyChecking=accept-new", "-o", "LogLevel=ERROR",
                    "-o", f"UserKnownHostsFile={DATA}/known-{server_id}", f"root@{address}"]

    def command(self, *command):
        return list(command) if self.local else [*self.ssh, shlex.join(command)]

    def ask(self, *arguments):
        """Runs agent.py on the target."""
        try:
            result = subprocess.run(self.command("python3", "-", self.root, *arguments), text=True,
                                    input=(HERE / "agent.py").read_text(), capture_output=True, timeout=90)
            if result.returncode == 0:
                return json.loads(result.stdout)
            problem = result.stderr.strip()[-500:]
        except subprocess.TimeoutExpired:
            problem = "no answer"
        except ValueError:
            problem = "unexpected answer"
        raise UserError(f"The server cannot be queried: {problem}")


# ---- Jobs -------------------------------------------------------------------

class Jobs:
    """Runs one job after the other for each server, and keeps the last ones."""

    def __init__(self):
        self.lock, self.items, self.queues, self.count = threading.Lock(), [], {}, 0

    def add(self, server_id, label, work):
        with self.lock:
            self.count += 1
            job = {"id": self.count, "server": server_id, "label": label, "state": "waiting", "output": "",
                   "time": time.time()}
            finished = [item for item in self.items if item["state"] in ("done", "failed")]
            for item in finished[:-19]:
                self.items.remove(item)
            self.items.append(job)
            if server_id not in self.queues:
                self.queues[server_id] = queue.Queue()
                threading.Thread(target=self.work, args=(self.queues[server_id],), daemon=True).start()
            self.queues[server_id].put((job, work))

    def work(self, jobs):
        while True:
            job, work = jobs.get()

            def report(text, job=job):
                job["output"] = (job["output"] + text.rstrip("\n") + "\n")[-20000:]

            job["state"], job["time"] = "running", time.time()
            try:
                work(report)
                job["state"] = "done"
            except (ApiError, UserError, OSError) as error:
                report(str(error))
                job["state"] = "failed"
            except Exception:  # keep the queue alive
                report(traceback.format_exc())
                job["state"] = "failed"

    def list(self):
        with self.lock:
            return [dict(job) for job in reversed(self.items)]


JOBS = Jobs()


def run_ctf(target, action, names):
    def work(report):
        command = target.command(f"{target.root}/ctf.sh", action, *names)
        with subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              text=True, errors="replace") as process:
            for line in process.stdout:
                report(line)
        if process.returncode:
            raise UserError(f"The command failed with code {process.returncode}.")
    return work


# ---- Information for new servers --------------------------------------------

def git(*arguments):
    result = subprocess.run(["git", "-C", str(ROOT), *arguments], capture_output=True, text=True, timeout=60,
                            env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    if result.returncode not in (0, 1):
        raise UserError(f"git: {result.stderr.strip()[-300:]}")
    return result.stdout


def repository():
    return re.search(r'^REPO_URL="([^"]+)"$', SETUP.read_text(), re.MULTILINE)[1]


def branches():
    return re.findall(r"refs/heads/(\S+)", git("ls-remote", "--heads", repository()))


def branch_challenges(branch):
    """The challenges of a branch on GitHub, because servers get them from there."""
    if branch not in branches():
        raise UserError(f"GitHub has no branch {branch}.")
    git("fetch", "--quiet", "--no-tags", repository(), f"refs/heads/{branch}")
    commit = git("rev-parse", "FETCH_HEAD").strip()
    levels = re.findall(r"challenges/([^/]+)/challenge\.conf:LEVEL=(\w+)",
                        git("grep", "^LEVEL=", commit, "--", "challenges/*/challenge.conf"))
    issues = re.findall(r"\*\*Known issue:\*\* (\d\d-[a-z0-9-]+)", git("show", f"{commit}:README.md"))
    return [{"id": name, "level": level, "issue": name in issues}
            for name, level in sorted(levels) if CHALLENGE.fullmatch(name)]


def own_address():
    try:
        with urllib.request.urlopen(ADDRESS_SERVICE, timeout=10) as response:
            return str(ipaddress.IPv4Address(response.read(100).decode().strip()))
    except (OSError, ValueError):
        return ""


def network(text):
    try:
        return str(ipaddress.IPv4Network(str(text).strip(), strict=False))
    except ValueError:
        raise UserError(f"'{text}' is not an IPv4 address or network.") from None


def access(data):
    """Returns (admin, participants) as networks."""
    admin = network(data.get("admin", ""))
    if ipaddress.ip_network(admin).prefixlen < 16:
        raise UserError("The address for SSH must not be a large network.")
    if data.get("everyone"):
        return admin, ["0.0.0.0/0"]
    return admin, [network(item) for item in re.split(r"[\s,;]+", str(data.get("participants", ""))) if item]


def setup_script(branch, names):
    text = SETUP.read_text()
    for variable, value in (("REPO_BRANCH", branch), ("CHALLENGES", " ".join(name[:2] for name in names))):
        text, count = re.subn(rf'^{variable}="[^"]*"$', f'{variable}="{value}"', text, flags=re.MULTILINE)
        if count != 1:
            raise UserError(f"{SETUP.name} has no setting {variable}.")
    return text


# ---- API of the page --------------------------------------------------------

def need_key():
    if not KEY:
        raise UserError("Add CTF_VULTR_KEY to config.env and restart the panel.")


def chosen(data):
    names = data.get("challenges")
    if not isinstance(names, list) or not names or not all(
            isinstance(name, str) and CHALLENGE.fullmatch(name) for name in names):
        raise UserError("Choose at least one challenge.")
    return names


def api_overview(_):
    result = {"key": bool(KEY), "error": "", "servers": [], "jobs": JOBS.list()}
    if KEY:
        try:
            result["servers"] = [
                {"id": item["id"], "name": item["label"], "address": item["main_ip"], "region": item["region"],
                 "plan": item["plan"], "created": item["date_created"],
                 "active": item["status"] == "active" and item["power_status"] == "running"}
                for item in vultr.servers(KEY)]
        except ApiError as error:
            result["error"] = str(error)
    return result


def api_jobs(_):
    return JOBS.list()


def api_status(data):
    return Target(data["server"]).ask("status")


def api_log(data):
    return Target(data["server"]).ask("log")


def api_secrets(data):
    return Target(data["server"]).ask("secrets", *chosen(data))


def api_action(data):
    action, names = data.get("action"), chosen(data)
    if action not in ACTIONS:
        raise UserError("Unknown action.")
    target = Target(data["server"])
    JOBS.add(target.id, f"{ACTIONS[action]}: {', '.join(names)}", run_ctf(target, action, names))


def api_options(_):
    need_key()
    return {"regions": vultr.regions(), "plans": vultr.plans(), "branches": branches(), "address": own_address()}


def api_branch(data):
    return branch_challenges(str(data.get("branch")))


def api_create(data):
    need_key()
    name, branch, names = str(data.get("name", "")), str(data.get("branch")), chosen(data)
    if not re.fullmatch(r"[a-z][a-z0-9-]{1,30}[a-z0-9]", name):
        raise UserError("Use 3 to 32 lower case letters, digits and dashes for the name.")
    if name in [item["label"] for item in vultr.servers(KEY)]:
        raise UserError("There is already a server with this name.")
    missing = set(names) - {item["id"] for item in branch_challenges(branch)}
    if missing:
        raise UserError(f"The branch {branch} on GitHub has no {', '.join(sorted(missing))}. Push it first.")
    admin, participants = access(data)
    created = vultr.create(KEY, name, str(data.get("region")), str(data.get("plan")), ssh_key(),
                           setup_script(branch, names), admin, participants)
    return {"id": created["id"]}


def api_access(data):
    """Shows or, with an address, changes who can reach a server."""
    group = vultr.server(KEY, data["server"])["firewall_group_id"]
    if "admin" in data:
        vultr.set_rules(KEY, group, *access(data))
    networks = vultr.rules(KEY, group).keys()
    admin = [item for port, item in networks if port == "22"]
    return {"admin": admin, "address": own_address(),
            "participants": sorted(item for port, item in networks if port != "22" and item not in admin)}


def api_delete(data):
    item = vultr.server(KEY, data["server"])
    if data.get("name") != item["label"]:
        raise UserError("The name does not match.")

    def work(report):
        vultr.delete(KEY, item["id"], report)
        (DATA / f"known-{item['id']}").unlink(missing_ok=True)
    JOBS.add(f"delete-{item['id']}", f"Delete server {item['label']}", work)


API = {f"/api/{name[4:]}": function for name, function in list(globals().items()) if name.startswith("api_")}


class Handler(BaseHTTPRequestHandler):
    timeout = 30
    protocol_version = "HTTP/1.1"

    def reply(self, status, body, kind="application/json"):
        if kind == "application/json":
            body = json.dumps(body).encode()
        self.send_response(status)
        for name, value in (
                ("Content-Type", f"{kind}; charset=utf-8"), ("Content-Length", str(len(body))),
                ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"),
                ("Referrer-Policy", "no-referrer"), ("Content-Security-Policy",
                 "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src data:; "
                 "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")):
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def known_host(self):
        # Other websites could reach 127.0.0.1 under a name of their own.
        if self.headers.get("Host") in (f"127.0.0.1:{PORT}", f"localhost:{PORT}"):
            return True
        self.close_connection = True
        self.reply(403, {"error": f"Open http://localhost:{PORT}"})
        return False

    def do_GET(self):
        if not self.known_host():
            return
        if self.path not in STATIC:
            self.reply(404, {"error": "Not found"})
            return
        name, kind = STATIC[self.path]
        self.reply(200, (HERE / name).read_bytes(), kind)

    def do_POST(self):
        if not self.known_host():
            return
        length = self.headers.get("Content-Length", "")
        # Browsers do not let other websites send this header.
        if self.headers.get("X-Panel") != "1" or not length.isdigit() or int(length) > 100_000:
            self.close_connection = True
            self.reply(403, {"error": "Request refused"})
            return
        try:
            data = json.loads(self.rfile.read(int(length)) or b"{}")
            if self.path not in API or not isinstance(data, dict):
                self.reply(404, {"error": "Not found"})
                return
            self.reply(200, API[self.path](data))
        except (ApiError, UserError) as error:
            self.reply(400, {"error": str(error)})
        except (ValueError, KeyError, TypeError) as error:
            self.reply(400, {"error": f"Invalid request or answer: {error!r}"})
        except subprocess.SubprocessError as error:
            self.reply(500, {"error": str(error)[-500:]})

    def log_message(self, *_):
        pass


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, *_):
        if not isinstance(sys.exception(), (ConnectionError, TimeoutError)):  # the browser closed the page
            traceback.print_exc()


if __name__ == "__main__":
    print(f"Control panel: http://localhost:{PORT} (stop with Ctrl+C)")
    try:
        Server(("127.0.0.1", PORT), Handler).serve_forever()
    except KeyboardInterrupt:
        print()
