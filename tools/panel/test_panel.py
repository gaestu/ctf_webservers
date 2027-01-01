#!/usr/bin/env python3
"""Tests the Vultr part and the protection of the panel against a simulated API. Nothing real is created."""
import base64
import http.client
import json
import os
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

KEY = "test-key"


class FakeVultr(BaseHTTPRequestHandler):
    """Keeps everything in memory. A firewall group stays in use for a moment after its server is gone."""
    address, fail_create, busy = "192.0.2.10", False, 0
    servers, groups, keys = {}, {}, []
    log_message = lambda *_: None

    def answer(self, status, body=None):
        data = b"" if body is None else json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def handle_call(self):
        cls, path = FakeVultr, self.path.split("?")[0].strip("/").split("/")
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        method = self.command
        if path == ["regions"]:
            return self.answer(200, {"regions": [{"id": "fra", "city": "Frankfurt", "country": "DE", "continent": "Europe"}]})
        if path == ["plans"]:
            plan = {"type": "vc2", "vcpu_count": 2, "locations": ["fra"], "deploy_ondemand": True}
            return self.answer(200, {"plans": [
                {**plan, "id": "small", "ram": 1024, "monthly_cost": 5, "hourly_cost": 0.007},
                {**plan, "id": "medium", "ram": 4096, "monthly_cost": 20, "hourly_cost": 0.027}]})
        if path == ["os"]:
            return self.answer(200, {"os": [{"id": 2284, "name": "Ubuntu 24.04 LTS x64"}]})
        if self.headers.get("Authorization") != f"Bearer {KEY}":
            return self.answer(401, {"error": "Invalid API token.", "status": 401})
        if path[0] == "ssh-keys":
            if method == "GET":
                return self.answer(200, {"ssh_keys": cls.keys})
            cls.keys.append({"id": f"key-{len(cls.keys)}", **body})
            return self.answer(201, {"ssh_key": cls.keys[-1]})
        if path[0] == "firewalls":
            if len(path) == 1:
                group = f"group-{len(cls.groups)}"
                cls.groups[group] = {}
                return self.answer(201, {"firewall_group": {"id": group}})
            rules = cls.groups[path[1]]
            if len(path) == 2:
                used = any(server["firewall_group_id"] == path[1] for server in cls.servers.values())
                if used or cls.busy:
                    cls.busy -= not used
                    return self.answer(400, {"error": "Firewall group is in use."})
                del cls.groups[path[1]]
                return self.answer(204)
            if method == "GET":
                return self.answer(200, {"firewall_rules": list(rules.values())})
            if method == "DELETE":
                del rules[int(path[3])]
                return self.answer(204)
            number = max(rules, default=0) + 1
            rules[number] = {"id": number, **body}
            return self.answer(201, {"firewall_rule": rules[number]})
        if path == ["instances"] and method == "GET":
            # Two pages, to test the cursor
            items, second = list(cls.servers.values()), "cursor=two" in self.path
            return self.answer(200, {"instances": items[1:] if second else items[:1],
                                     "meta": {"links": {"next": "" if second or len(items) < 2 else "two"}}})
        if path == ["instances"]:
            if cls.fail_create:
                return self.answer(400, {"error": "Server limit reached."})
            number = f"server-{len(cls.servers)}"
            cls.servers[number] = {
                "id": number, "main_ip": cls.address, "status": "active", "power_status": "running",
                "date_created": "2027-01-01T12:00:00+00:00", **body}
            return self.answer(202, {"instance": cls.servers[number]})
        if method == "DELETE" and path[1] in cls.servers:
            del cls.servers[path[1]]
            return self.answer(204)
        return self.answer(404, {"error": "Not found"})

    do_GET = do_POST = do_DELETE = handle_call


def serve(handler, port=0):
    server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


class VultrTest(unittest.TestCase):
    def setUp(self):
        FakeVultr.servers.clear(), FakeVultr.groups.clear(), FakeVultr.keys.clear()
        FakeVultr.fail_create, FakeVultr.busy = False, 0

    def create(self, name="one", participants=("198.51.100.0/24",)):
        return vultr.create(KEY, name, "fra", "medium", "ssh-ed25519 AAAA ctf-panel\n", "#!/bin/bash\n",
                            "203.0.113.5/32", list(participants))

    def test_create(self):
        server = self.create()
        self.assertEqual(base64.b64decode(server["user_data"]), b"#!/bin/bash\n")
        self.assertEqual((server["tags"], server["enable_ipv6"], server["os_id"]), ([vultr.TAG], False, 2284))
        self.assertEqual(vultr.rules(KEY, server["firewall_group_id"]).keys(), {
            ("22", "203.0.113.5/32"), (vultr.PORTS, "203.0.113.5/32"), (vultr.PORTS, "198.51.100.0/24")})
        self.create("two")
        self.assertEqual(len(FakeVultr.keys), 1)
        self.assertEqual([item["label"] for item in vultr.servers(KEY)], ["one", "two"])

    def test_failed_create_leaves_nothing(self):
        FakeVultr.fail_create = True
        with self.assertRaisesRegex(vultr.ApiError, "Server limit"):
            self.create()
        self.assertEqual(FakeVultr.groups, {})

    def test_change_access(self):
        group = self.create()["firewall_group_id"]
        vultr.set_rules(KEY, group, "192.0.2.77/32", ["0.0.0.0/0"])
        self.assertEqual(vultr.rules(KEY, group).keys(), {
            ("22", "192.0.2.77/32"), (vultr.PORTS, "192.0.2.77/32"), (vultr.PORTS, "0.0.0.0/0")})

    def test_delete(self):
        server, FakeVultr.busy = self.create(), 2
        vultr.delete(KEY, server["id"], lambda text: None, pause=0)
        self.assertEqual((FakeVultr.servers, FakeVultr.groups), ({}, {}))

    def test_foreign_servers_are_safe(self):
        FakeVultr.servers["foreign"] = {"id": "foreign", "label": "mail", "tags": [], "firewall_group_id": ""}
        self.assertEqual(vultr.servers(KEY), [])
        with self.assertRaises(vultr.ApiError):
            vultr.delete(KEY, "foreign")
        self.assertIn("foreign", FakeVultr.servers)

    def test_wrong_key(self):
        with self.assertRaisesRegex(vultr.ApiError, "401: Invalid API token"):
            vultr.servers("wrong")


class PanelTest(unittest.TestCase):
    def request(self, method, path, body="{}", **headers):
        connection = http.client.HTTPConnection("127.0.0.1", panel.PORT, timeout=10)
        connection.request(method, path, body if method == "POST" else None,
                           {"Host": f"localhost:{panel.PORT}", "X-Panel": "1", **headers})
        reply = connection.getresponse()
        text = reply.read().decode()
        connection.close()
        return reply.status, text

    def test_requests_of_other_websites(self):
        self.assertEqual(self.request("GET", "/")[0], 200)
        self.assertEqual(self.request("GET", "/", Host="evil.example")[0], 403)
        self.assertEqual(self.request("POST", "/api/jobs", Host="evil.example")[0], 403)
        self.assertEqual(self.request("POST", "/api/jobs", **{"X-Panel": ""})[0], 403)
        self.assertEqual(self.request("POST", "/api/jobs")[0], 200)
        for path in ("/../panel.py", "/vultr.py", "/api/jobs"):
            self.assertEqual(self.request("GET", path)[0], 404)

    def test_invalid_input(self):
        for body in ({"action": "up", "challenges": ["05; id"]}, {"action": "up", "challenges": []},
                     {"action": "exec", "challenges": ["05-night-shift"]}, {"action": "up", "challenges": "05"}):
            status, text = self.request("POST", "/api/action", json.dumps({"server": "local", **body}))
            self.assertEqual(status, 400, text)
        self.assertEqual(self.request("POST", "/api/action", "[]")[0], 404)
        self.assertEqual(self.request("POST", "/api/action", "{")[0], 400)
        for admin in ("", "0.0.0.0/0", "10.0.0.0/8", "example.com"):
            with self.assertRaises(panel.UserError):
                panel.access({"admin": admin})
        self.assertEqual(panel.access({"admin": "192.0.2.1", "participants": "198.51.100.7/24, 203.0.113.9"}),
                         ("192.0.2.1/32", ["198.51.100.0/24", "203.0.113.9/32"]))

    def test_setup_script(self):
        text = panel.setup_script("dev", ["05-night-shift", "33-signal-box"])
        self.assertIn('\nREPO_BRANCH="dev"\n', text)
        self.assertIn('\nCHALLENGES="05 33"\n', text)


fake = serve(FakeVultr)
os.environ.update(CTF_VULTR_URL=f"http://127.0.0.1:{fake.server_port}", CTF_VULTR_KEY=KEY, CTF_PANEL_PORT="0")
sys.path.insert(0, str(Path(__file__).parent))
import panel  # noqa: E402
import vultr  # noqa: E402

if __name__ == "__main__":
    panel.PORT = serve(panel.Handler).server_port
    unittest.main()
