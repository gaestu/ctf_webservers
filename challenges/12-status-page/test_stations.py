#!/usr/bin/env python3
"""Solves all stations over HTTP, using only what the pages say.

Usage: test_stations.py [URL]. Without a URL, it tests the application with many seeds (needs Flask).
"""
import importlib
import json
import os
import re
import sys
import threading
from http.client import HTTPConnection
from pathlib import Path
from urllib.parse import urlsplit

CODE = re.compile(r"\b[0-9a-f]{12}\b")


def solve(host):
    def ask(path, method="GET", **headers):
        connection = HTTPConnection(host, timeout=10)
        connection.request(method, path, headers={key.replace("_", "-"): value for key, value in headers.items()})
        reply = connection.getresponse()
        text = reply.read().decode()
        connection.close()
        return reply.status, reply.headers, text

    def address(code, name):
        status, _, page = ask(f"/station/{code}")
        assert status == 200
        path = f"/station/{code}/{name}"
        assert path in page
        return path, page

    codes = []

    # 1: the code is only in the redirect, not on the pages before and after it
    status, headers, text = ask("/lamp-room")
    assert status == 302 and not CODE.search(text)
    assert not CODE.search(ask("/")[2] + ask(headers["Location"])[2])
    codes.append(headers["Lamp-Code"])

    # 2: the page names no method, the header Allow does
    path, page = address(codes[-1], "switch")
    status, headers, text = ask(path)
    allowed = set(headers["Allow"].split(", "))
    assert status == 405 and not CODE.search(text) and allowed == {"PUT", "DELETE", "OPTIONS"}
    assert set(ask(path, "OPTIONS")[1]["Allow"].split(", ")) == allowed
    assert not any(method in page for method in allowed)
    assert ask(path, "POST")[0] == 405 and not CODE.search(ask(path, "DELETE")[2])
    status, _, text = ask(path, "PUT")
    assert status == 200
    codes.append(CODE.search(text)[0])

    # 3: browsers and clients without a preference get the page
    path, _ = address(codes[-1], "weather")
    for accept in ("*/*", "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"):
        status, headers, text = ask(path, Accept=accept)
        assert status == 200 and headers["Content-Type"].startswith("text/html") and not CODE.search(text)
    assert ask(path)[1]["Content-Type"].startswith("text/html")
    assert ask(path, Accept="image/png")[0] == 406
    status, headers, text = ask(path, Accept="application/json")
    assert headers["Content-Type"] == "application/json" and headers["Vary"] == "Accept"
    codes.append(json.loads(text)["code_for_station_4"])

    # 4: only parts, and never more than 1024 bytes
    path, page = address(codes[-1], "logbook")
    assert ask(path)[0] == 403 and ask(path, Range="bytes=0-9,20-29")[0] == 403
    status, headers, text = ask(path, Range="bytes=0-")
    size = int(headers["Content-Range"].rpartition("/")[2])
    assert status == 206 and len(text) == 1024 and headers["Content-Range"] == f"bytes 0-1023/{size}"
    assert ask(path, Range="bytes=-80")[1]["Content-Range"] == f"bytes {size - 80}-{size - 1}/{size}"
    status, headers, _ = ask(path, Range=f"bytes={size}-")
    assert status == 416 and headers["Content-Range"] == f"bytes */{size}"
    start, length = map(int, re.search(r"starts at byte (\d+) and is (\d+)\s+bytes long", page).groups())
    status, headers, text = ask(path, Range=f"bytes={start}-{start + length - 1}")
    assert status == 206 and len(text) == length and text.endswith("\n")
    assert headers["Content-Length"] == str(length) and headers["Accept-Ranges"] == "bytes"
    codes.append(re.search(r"station 5: ([0-9a-f]{12})", text)[1])

    # 5: the flag is only in the reply with status 304
    path, _ = address(codes[-1], "lamp")
    status, headers, text = ask(path)
    assert status == 200 and "CTF" not in str(headers) + text
    flags = set()
    for condition in ({"If_None_Match": headers["ETag"]}, {"If_Modified_Since": headers["Last-Modified"]}):
        status, reply, text = ask(path, **condition)
        assert status == 304 and not text and reply["ETag"] == headers["ETag"]
        flags.add(reply["Lamp-Flag"])
    status, reply, _ = ask(path, If_None_Match='"other"')
    assert status == 200 and "Lamp-Flag" not in reply
    assert len(flags) == 1 and len(set(codes)) == 4

    # Codes only open their own station, and the form leads there
    assert ask(f"/station/{codes[0]}/weather")[0] == 404 and ask("/station/0123456789ab")[0] == 404
    assert ask(f"/station?code=+{codes[1].upper()}+")[1]["Location"] == f"/station/{codes[1]}"
    return codes, flags.pop()


def test_seeds(seeds):
    from werkzeug.serving import WSGIRequestHandler, make_server
    WSGIRequestHandler.log = lambda *_: None
    sys.path.insert(0, str(Path(__file__).parent / "app"))
    os.environ.update(FLAG="", SEED="")
    import app
    seen = set()
    for seed in seeds:
        os.environ.update(FLAG=f"CTF{{test_{seed}}}", SEED=str(seed))
        importlib.reload(app)
        server = make_server("127.0.0.1", 0, app.app, threaded=True)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        codes, flag = solve(f"127.0.0.1:{server.server_port}")
        server.shutdown()
        server.server_close()
        assert flag == os.environ["FLAG"]
        seen.update(codes)
    assert len(seen) == 4 * len(seeds), "two seeds share a code"
    print(f"ok, {len(seeds)} seeds")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        print("ok,", solve(urlsplit(sys.argv[1]).netloc)[1])
    else:
        test_seeds(range(100))
