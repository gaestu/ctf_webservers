#!/usr/bin/env python3
"""Solves the challenge from the evidence alone and compares the answers."""
import os
import re
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "report"))
from evidence import create  # noqa: E402

ACCESS = re.compile(r'(\S+) - - \[(\S+) \+0000\] "([^"]+)" (\d+) (\d+) "[^"]*" "[^"]*" ([\d.]+)')
ERROR = re.compile(r'(\S+ \S+) \[\w+\] \d+#\d+: \*\d+ (.*?), client: (\S+), server: \S+, request: "([^"]+)"(.*)')
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def reasons(files):
    """Matches each status code with the messages for the same client, request and second."""
    messages = defaultdict(list)
    for line in files["logs/error.log"].splitlines():
        time, message, client, request, _ = ERROR.fullmatch(line).groups()
        messages[time, client, request].append(message)
    found = defaultdict(list)
    for line in files["logs/access.log"].splitlines():
        client, time, request, status, _, _ = ACCESS.fullmatch(line).groups()
        day, month, year, clock = re.fullmatch(r"(\d+)/(\w+)/(\d+):(.+)", time).groups()
        key = f"{year}/{MONTHS.index(month) + 1:02d}/{day} {clock}", client, request
        if status in ("403", "413", "502", "503", "504"):
            assert messages[key], f"no message for status {status}"
            found[status].append((request.split()[1], messages[key][0]))
    return found


def only(values):
    values = set(values)
    assert len(values) == 1, f"ambiguous: {values}"
    return values.pop()


def body_limit(files, path):
    """Exact locations come first, then the regular expression for PHP, then the server and the http block."""
    site = files["nginx/sites-enabled/relay"]
    blocks = dict(re.findall(r"\n    location ([^{]+) \{\n(.*?)\n    \}", site, re.S))
    outside = re.sub(r"\n    location [^{]+ \{\n.*?\n    \}", "", site, flags=re.S)
    block = blocks.get(f"= {path}", blocks[r"~ \.php$"])
    return next(match[0] for text in (block, outside, files["nginx/nginx.conf"])
                if (match := re.search(r"client_max_body_size \w+;", text)))


def closed_directory(files, path):
    """The first directory on the way to the file that www-data may not enter."""
    groups = {"www-data"} | {line.split(":")[0] for line in files["system/groups.txt"].splitlines()
                             if "www-data" in line.split(":")[3].split(",")}
    entries = {}
    for part in files["system/permissions.txt"].split("\n\n"):
        folder, _, *rows = part.strip().splitlines()
        for row in rows:
            mode, _, owner, group, *_, name = row.split()
            if name not in (".", ".."):
                entries[f"{folder[:-1]}/{name}"] = mode, owner, group
    closed = []
    for index in range(len("/srv/www/relay/".split("/")), len(path.split("/"))):
        folder = "/".join(path.split("/")[:index])
        mode, owner, group = entries[folder]
        if mode[3 if owner == "www-data" else 6 if group in groups else 9] != "x":
            closed.append(folder)
    assert len(closed) == 1
    return closed[0]


def solve(files):
    found = reasons(files)
    assert all("too large body" in message for _, message in found["413"])
    socket = only(re.fullmatch(r"connect\(\) to unix:(\S+) failed \(2: .*", message)[1] for _, message in found["502"])
    listening = re.findall(r"^listen = (\S+)", files["php/8.4/fpm/pool.d/www.conf"] + files["php/8.4/fpm/pool.d/studio.conf"], re.M)
    assert socket not in listening and socket in files["nginx/sites-enabled/relay"]
    for path in listening:
        assert path.rpartition("/")[2] in files["system/permissions.txt"]

    rewrites = re.findall(r"rewrite (\S+) /(\S+)\?", files["nginx/sites-enabled/relay"])
    script = only(next(target for pattern, target in rewrites if re.search(pattern, path))
                  for path, message in found["504"] if "upstream timed out" in message)
    paths = [re.fullmatch(r'open\(\) "(\S+)" failed \(13: Permission denied\)', message)[1] for _, message in found["403"]]

    # Approaches that must fail
    slow = Counter(re.findall(r"script_filename = \S+/(\S+)", files["logs/php8.4-fpm.www.slow.log"]))
    assert slow.most_common(1)[0][0] != script, "the slow log is enough"
    longest = max((ACCESS.fullmatch(line) for line in files["logs/access.log"].splitlines()
                   if ".php" in line), key=lambda match: float(match[6]))
    assert script not in longest[3]
    directory = only(closed_directory(files, path) for path in paths)
    assert directory not in {os.path.dirname(path) for path in paths}, "the folder of the file is the answer"
    zones = set(re.findall(r'by zone "(\w+)"', files["logs/error.log"]))
    assert len(zones) == 3 and "max_children setting" in files["logs/php8.4-fpm.log"]
    return {
        "body": only(body_limit(files, path) for path, _ in found["413"]),
        "socket": socket,
        "limit": only(re.search(r'by zone "(\w+)"', message)[1] for _, message in found["503"]),
        "script": script,
        "directory": directory,
    }


def check(seed):
    files, answers = create(str(seed))
    assert create(str(seed)) == (files, answers), "the evidence is not reproducible"
    assert solve(files) == answers, f"seed {seed}"
    return tuple(answers.values())


if __name__ == "__main__":
    with ProcessPoolExecutor(max_workers=min(4, os.cpu_count() or 1)) as pool:
        results = list(pool.map(check, range(200), chunksize=10))
    assert len(set(results)) == len(results), "two seeds have the same answers"
    print(f"ok, {len(results)} seeds")
