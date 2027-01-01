#!/usr/bin/env python3
"""Solves the challenge from the configuration, pages and logs alone and compares the answers."""
import os
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

sys.path.insert(0, str(Path(__file__).parent / "report"))
from evidence import create  # noqa: E402

LINE = re.compile(r'(\S+) - - \[([^]]+) \+0000\] "(\S+) (\S+) HTTP/1\.[01]" (\d+) (\d+) "[^"]*" "[^"]*"(?: (\w+))?')
SECONDS = {"m": 60, "h": 3600}


def read_log(text):
    rows = []
    for line in text.splitlines():
        client, time, method, url, status, size, state = LINE.fullmatch(line).groups()
        rows.append({"client": client, "time": datetime.strptime(time, "%d/%b/%Y:%H:%M:%S"), "method": method,
                     "url": url, "path": urlsplit(url).path, "args": dict(parse_qsl(urlsplit(url).query)),
                     "status": int(status), "size": int(size), "state": state})
    assert [row["time"] for row in rows] == sorted(row["time"] for row in rows)
    return rows


def locations(config):
    return dict(re.findall(r"location = (/\S+) \{\n(.*?)\n        \}", config, re.DOTALL))


def seconds(row, earlier):
    return int((row["time"] - earlier["time"]).total_seconds())


def solve(files):
    cache_config, origin_config = files["cache/nginx.conf"], files["origin/nginx.conf"]
    cache, origin = read_log(files["cache/access.log"]), read_log(files["origin/access.log"])

    # 1: proxy_cache_valid only replaces the lifetime from the origin if Cache-Control is ignored
    allowed = {path: int(age[1]) for path, rules in locations(origin_config).items()
               if (age := re.search(r"max-age=(\d+)", rules))}
    valid, ignoring = {}, set()
    for path, rules in locations(cache_config).items():
        if rule := re.search(r"proxy_cache_valid 200 (\d+)([mh]);", rules):
            valid[path] = int(rule[1]) * SECONDS[rule[2]]
            if "proxy_ignore_headers Cache-Control;" in rules:
                ignoring.add(path)
    longer = [path for path in ignoring if valid[path] > allowed[path]]
    assert len(longer) == 1
    path = longer[0]
    assert len(ignoring) == 2 and sum(valid[name] > allowed[name] for name in valid) == 2
    assert max(valid, key=valid.get) != path, "the largest number in the configuration is the answer"

    # The log agrees: no entry of another path is used for longer than the origin allows
    key_names = re.findall(r"\$arg_(\w+)", re.search(r'proxy_cache_key "(.*)";', cache_config)[1])
    fetched, collisions = {}, []
    for row in cache:
        key = (row["path"], *(row["args"].get(name) for name in key_names))
        if row["state"] != "HIT":
            fetched[key] = row
        elif key in fetched:
            age, limit = seconds(row, fetched[key]), allowed.get(row["path"], 300)
            assert age <= (valid[path] if row["path"] == path else limit)
            collisions.append((fetched[key], row))

    # 2: the origin uses the parameter to choose the page
    used = set(re.findall(r"map \$arg_(\w+)", origin_config))
    missing = used - set(key_names)
    seen = {name for row in cache for name in row["args"]}
    assert len(used) == 3 and len(missing) == 1 and seen - set(key_names) == missing | {"ref"}
    parameter = missing.pop()

    # 3: a hit with another value than the request that filled the entry
    pairs = [(first, second) for first, second in collisions
             if first["args"].get(parameter) != second["args"].get(parameter)]
    assert len(pairs) == 1
    first, second = pairs[0]
    assert first["client"] != second["client"] and first["size"] == second["size"]
    sizes = {len(text) for name, text in files.items() if name.startswith(f"origin/html{second['path']}/")}
    assert len(sizes) == sum(name.startswith(f"origin/html{second['path']}/") for name in files)
    names = re.findall(r"\$\{(\w+)\}", locations(origin_config)[second["path"]])
    page = f"origin/html{second['path']}/{'-'.join(second['args'][name] for name in names)}.html"
    assert len(files[page]) != second["size"], "the second customer got the right page"
    # Every other reply has the size of the page that was asked for
    for row in cache:
        if row["path"] == second["path"] and row is not second:
            assert row["size"] == len(files[f"origin/html{row['path']}/{'-'.join(row['args'][n] for n in names)}.html"])
    # Obvious but wrong: two requests in a row with different values, the second one from the cache
    same_path = [row for row in cache if row["path"] == second["path"]]
    naive = [1 for one, two in zip(same_path, same_path[1:])
             if two["state"] == "HIT" and one["args"][parameter] != two["args"][parameter]]
    assert len(naive) > 5, "the pair is too easy to find"

    # 4: from the upload to the last reply with the size of the old page
    upload = [row for row in origin if row["method"] == "PUT" and row["url"] == f"/upload{path}.html"]
    assert len(upload) == 1 and sum(row["method"] == "PUT" for row in origin) == 5
    after = [row for row in cache if row["path"] == path and row["time"] >= upload[0]["time"]]
    new = len(files[f"origin/html{path}.html"])
    last = [row for row in after if row["size"] != new][-1]
    first_new = next(row for row in after if row["size"] == new)
    assert first_new["state"] == "EXPIRED" and last["state"] == "HIT" and last["time"] < first_new["time"]
    visible = seconds(last, upload[0])
    filled = [row for row in cache if row["path"] == path and row["state"] != "HIT" and row["time"] < upload[0]["time"]][-1]
    assert 1800 < visible < min(seconds(first_new, upload[0]), valid[path] - seconds(upload[0], filled))

    # Both logs tell the same story
    misses = [(row["time"], row["url"], row["status"], row["size"]) for row in cache if row["state"] != "HIT"]
    assert sorted(misses) == sorted((row["time"], row["url"], row["status"], row["size"]) for row in origin
                                    if row["method"] == "GET")
    return {"path": path, "parameter": parameter, "customers": {first["client"], second["client"]},
            "seconds": str(visible)}


def check(seed):
    files, answers = create(str(seed))
    assert create(str(seed)) == (files, answers), "the evidence is not reproducible"
    expected = answers | {"customers": set(answers["customers"].split(", "))}
    assert solve(files) == expected, f"seed {seed}"
    return tuple(answers.values())


if __name__ == "__main__":
    with ProcessPoolExecutor(max_workers=min(4, os.cpu_count() or 1)) as pool:
        results = list(pool.map(check, range(100), chunksize=5))
    assert len(set(results)) == len(results), "two seeds have the same answers"
    print(f"ok, {len(results)} seeds")
