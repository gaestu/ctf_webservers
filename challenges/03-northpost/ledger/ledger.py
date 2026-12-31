"""Internal account service of Northpost. Trusts every caller on its network."""
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ACCOUNTS = {
    "4100": {"name": "Depot West", "balance": 18240.50, "memo": "Quarterly budget"},
    "4200": {"name": "Depot North", "balance": 9120.00, "memo": "Includes coffee"},
    "9000": {"name": "Reserve", "balance": 750000.00, "memo": os.environ["FLAG"]},
}


class Handler(BaseHTTPRequestHandler):
    timeout = 5

    def do_GET(self):
        path = self.path.split("?")[0].rstrip("/")
        if path == "":
            self.reply(200, {"service": "ledger", "endpoints": ["/accounts", "/accounts/<number>"]})
        elif path == "/accounts":
            self.reply(200, {number: account["name"] for number, account in ACCOUNTS.items()})
        elif path.removeprefix("/accounts/") in ACCOUNTS:
            self.reply(200, ACCOUNTS[path.removeprefix("/accounts/")])
        else:
            self.reply(404, {"error": "not found"})

    def reply(self, status, data):
        body = json.dumps(data, indent=2).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


ThreadingHTTPServer(("0.0.0.0", 9000), Handler).serve_forever()
