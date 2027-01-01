#!/usr/bin/env python3
"""Solves the challenge from the logs alone and compares the answers."""
import gzip
import json
import os
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).parent / "report"))
from evidence import create  # noqa: E402

NGINX = re.compile(r'(\S+) - - \[([^\]]+)\] "GET ')
APACHE = re.compile(r'\S+ \d+ \d+ \d+ (\S+ \S+) (\S+) "GET ')
HAPROXY = re.compile(r"(\w+ +\d+ \S+) \S+ haproxy\[\d+\]: (\S+):\d+ \[([^\]]+)\.\d+\] ")


def parse(software, zone, line):
    """Returns (UTC time in seconds, client, time as written)."""
    if software == "nginx":
        client, text = NGINX.match(line).groups()
        time = datetime.strptime(text, "%d/%b/%Y:%H:%M:%S %z")
        return int(time.timestamp()), client, time.replace(tzinfo=timezone.utc).timestamp()
    if software == "caddy":
        entry = json.loads(line)
        return int(entry["ts"]), entry["request"]["client_ip"], int(entry["ts"])
    if software == "apache":
        text, client = APACHE.match(line).groups()
        time = datetime.strptime(text, "%d.%m.%Y %H:%M:%S")
    else:
        written, client, text = HAPROXY.match(line).groups()
        time = datetime.strptime(text, "%d/%b/%Y:%H:%M:%S")
        assert f"{time:%b} {time.day:2} {time:%H:%M:%S}" == written, "the two times of HAProxy differ"
    return int(time.replace(tzinfo=zone).timestamp()), client, time.replace(tzinfo=timezone.utc).timestamp()


def load(files):
    """Returns {server: [(UTC time, client, time as written)]} in the order of time."""
    logs = {}
    for name, content in files.items():
        server, _, path = name.partition("/")
        if not path.startswith("var/log/"):
            continue
        software = next(s for s in ("nginx", "caddy", "apache", "haproxy") if s in path)
        zone = ZoneInfo(files[f"{server}/etc/timezone"].strip())
        text = gzip.decompress(content).decode() if name.endswith(".gz") else content
        logs.setdefault(server, []).extend(parse(software, zone, line) for line in text.splitlines())
    return {server: sorted(rows) for server, rows in logs.items()}


def longest_silence(rows, column):
    times = sorted(row[column] for row in rows)
    return max((after - before, before, after) for before, after in zip(times, times[1:]))


def order_of(logs, client, column):
    first = {server: min(row[column] for row in rows if row[1] == client) for server, rows in logs.items()}
    return ", ".join(sorted(first, key=first.get))


def solve(files):
    customer = re.search(r"address was (\S+)\.\n", files["request.txt"])[1]
    logs = load(files)
    assert len(logs) == 4
    times = [row[0] for rows in logs.values() for row in rows if row[1] == customer]
    hours, rest = divmod(max(times) - min(times), 3600)

    silence = {server: longest_silence(rows, 0) for server, rows in logs.items()}
    broken = max(silence, key=silence.get)
    assert silence[broken][0] > 1900 and all(silence[s][0] <= 62 for s in logs if s != broken), "the gap is ambiguous"

    # A clock that changes skips an hour as written, although no time is missing.
    changing = [server for server, rows in logs.items() if 3600 <= longest_silence(rows, 2)[0] < 3700]
    assert len(changing) == 1 and changing[0] != broken, "the server with the changing clock is ambiguous"

    assert order_of(logs, customer, 2) != order_of(logs, customer, 0), "the times as written give the right order"
    written = [row[2] for rows in logs.values() for row in rows if row[1] == customer]
    assert max(written) - min(written) != max(times) - min(times), "the times as written give the right duration"
    similar = [row[0] for rows in logs.values() for row in rows if row[1].startswith(customer)]
    assert min(similar) < min(times) and max(similar) > max(times), "a search for the prefix gives the right duration"
    utc = lambda time: f"{datetime.fromtimestamp(time, timezone.utc):%Y-%m-%d %H:%M:%S}"
    return {"order": order_of(logs, customer, 0), "duration": f"{hours:02}:{rest // 60:02}:{rest % 60:02}",
            "gap_start": utc(silence[broken][1]), "gap_end": utc(silence[broken][2]), "changing": changing[0]}


def check(seed):
    files, answers = create(str(seed))
    if seed % 10 == 0:
        assert create(str(seed)) == (files, answers), "the evidence is not reproducible"
    assert solve(files) == answers, f"seed {seed}"
    return tuple(answers.values())


if __name__ == "__main__":
    with ProcessPoolExecutor(max_workers=min(4, os.cpu_count() or 1)) as pool:
        results = list(pool.map(check, range(100), chunksize=5))
    assert len(set(results)) == len(results), "two seeds have the same answers"
    print(f"ok, {len(results)} seeds")
