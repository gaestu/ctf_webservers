"""The few calls of the Vultr API (v2) that the panel needs."""
import base64
import ipaddress
import json
import os
import time
import urllib.error
import urllib.request

URL = os.environ.get("CTF_VULTR_URL", "https://api.vultr.com/v2")
TAG = "ctf-panel"  # the panel only shows and deletes servers with this tag
PORTS = "8001:8099"
OS_NAME = "Ubuntu 24.04 LTS x64"


class ApiError(Exception):
    pass


def call(key, method, path, body=None):
    headers = {"Content-Type": "application/json", "User-Agent": "ctf-panel"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    request = urllib.request.Request(URL + path, None if body is None else json.dumps(body).encode(), headers,
                                     method=method)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            text = response.read()
    except urllib.error.HTTPError as error:
        text = error.read(2000).decode("utf-8", "replace")
        try:
            text = json.loads(text)["error"]
        except (ValueError, KeyError, TypeError):
            pass
        raise ApiError(f"Vultr answered {error.code}: {text}") from None
    except OSError as error:
        raise ApiError(f"Vultr cannot be reached: {error}") from None
    return json.loads(text) if text else {}


def listing(key, path, name):
    """Returns all pages of a list."""
    items, cursor = [], ""
    while True:
        reply = call(key, "GET", f"{path}{'&' if '?' in path else '?'}per_page=500{cursor}")
        items += reply.get(name) or []
        following = ((reply.get("meta") or {}).get("links") or {}).get("next")
        if not following:
            return items
        cursor = f"&cursor={following}"


def regions():
    return [{"id": r["id"], "name": f"{r['city']}, {r['country']}", "continent": r["continent"]}
            for r in listing(None, "/regions", "regions")]


def plans():
    result = []
    for plan in listing(None, "/plans", "plans"):
        if (plan["type"] in ("vc2", "vhf", "vhp") and plan["ram"] >= 2048 and 0 < plan["monthly_cost"] <= 200
                and plan.get("deploy_ondemand", True)):
            result.append({"id": plan["id"], "cpus": plan["vcpu_count"], "ram": plan["ram"],
                           "month": plan["monthly_cost"], "hour": plan["hourly_cost"],
                           "regions": plan["locations"]})
    return sorted(result, key=lambda plan: (plan["month"], plan["id"]))


def servers(key):
    return [server for server in listing(key, "/instances", "instances") if TAG in (server.get("tags") or [])]


def server(key, server_id):
    found = [item for item in servers(key) if item["id"] == server_id]
    if not found:
        raise ApiError("This server does not exist, or it was not created by the panel.")
    return found[0]


def ssh_key_id(key, public_key):
    wanted = public_key.split()[:2]
    for item in listing(key, "/ssh-keys", "ssh_keys"):
        if item["ssh_key"].split()[:2] == wanted:
            return item["id"]
    return call(key, "POST", "/ssh-keys", {"name": TAG, "ssh_key": public_key.strip()})["ssh_key"]["id"]


def wanted_rules(admin, participants):
    """SSH for the admin, the challenges for the participants and the admin."""
    rules = {("22", str(ipaddress.ip_network(admin)))}
    rules |= {(PORTS, str(ipaddress.ip_network(network))) for network in [*participants, admin]}
    return rules


def rules(key, group):
    return {(rule["port"].replace(" ", "").replace("-", ":"), f"{rule['subnet']}/{rule['subnet_size']}"): rule["id"]
            for rule in listing(key, f"/firewalls/{group}/rules", "firewall_rules")}


def set_rules(key, group, admin, participants):
    current, wanted = rules(key, group), wanted_rules(admin, participants)
    for port, network in sorted(wanted - current.keys()):
        address, size = network.split("/")
        call(key, "POST", f"/firewalls/{group}/rules", {
            "ip_type": "v4", "protocol": "tcp", "port": port, "subnet": address, "subnet_size": int(size),
            "notes": "SSH" if port == "22" else "challenges"})
    for rule in current.keys() - wanted:
        call(key, "DELETE", f"/firewalls/{group}/rules/{current[rule]}")


def create(key, name, region, plan, public_key, setup_script, admin, participants):
    systems = [item["id"] for item in listing(None, "/os", "os") if item["name"] == OS_NAME]
    if not systems:
        raise ApiError(f"Vultr does not offer {OS_NAME} any more.")
    key_id = ssh_key_id(key, public_key)
    group = call(key, "POST", "/firewalls", {"description": f"{TAG} {name}"})["firewall_group"]["id"]
    try:
        # The rules come first, so the server is never open to everyone.
        set_rules(key, group, admin, participants)
        return call(key, "POST", "/instances", {
            "region": region, "plan": plan, "os_id": systems[0], "label": name, "hostname": name, "tags": [TAG],
            "sshkey_id": [key_id], "firewall_group_id": group, "enable_ipv6": False, "backups": "disabled",
            "activation_email": False, "user_data": base64.b64encode(setup_script.encode()).decode()})["instance"]
    except ApiError:
        call(key, "DELETE", f"/firewalls/{group}")
        raise


def delete(key, server_id, report=print, pause=5):
    """Deletes a server of the panel and then its firewall group."""
    group = server(key, server_id).get("firewall_group_id")
    call(key, "DELETE", f"/instances/{server_id}")
    report("The server is deleted.")
    for attempt in range(24 if group else 0):
        try:
            call(key, "DELETE", f"/firewalls/{group}")
            report("Its firewall group is deleted.")
            return
        except ApiError as error:  # still in use until the server is gone
            if attempt == 23:
                report(f"The firewall group {group} is left over, it costs nothing. {error}")
        time.sleep(pause)
