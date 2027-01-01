#!/usr/bin/env python3
"""Solves the challenge from the log files alone and compares the answers."""
import os
import re
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "report"))
from evidence import create  # noqa: E402

LINE = re.compile(r'(\S+) - (\S+) \[[^:]+:(\S+) \+0000\] "(\S+) (\S+) [^"]+" (\d+) (\d+) "[^"]*" "([^"]*)"')


def solve(access, errors):
    rows = [LINE.fullmatch(line).groups() for line in access.splitlines()]
    missing = Counter(row[0] for row in rows if row[5] == "404").most_common(2)
    client = missing[0][0]
    assert missing[0][1] > 5 * missing[1][1], "the scan does not stand out"
    assert Counter(row[0] for row in rows).most_common(1)[0][0] != client, "the busiest client is the intruder"

    own = [row for row in rows if row[0] == client]
    last_scan = max(index for index, row in enumerate(own) if row[5] == "404")
    agents = {row[7] for row in own[last_scan + 1:]} - {own[last_scan][7]}
    assert len(agents) == 1, "the user agent is ambiguous"
    names = set(re.findall(rf'user "([^"]+)" was not found in \S+ client: {re.escape(client)},', errors))
    return {
        "client": client,
        "names": str(len(names)),
        "time": next(row[2] for row in own if row[5] == "200" and row[4].startswith("/admin/")),
        "agent": agents.pop(),
        "bytes": str(sum(int(row[6]) for row in own)),
    }


def check(seed):
    files, answers = create(str(seed))
    assert create(str(seed)) == (files, answers), "the evidence is not reproducible"
    assert solve(files["access.log"], files["error.log"]) == answers, f"seed {seed}"
    return tuple(answers.values())


if __name__ == "__main__":
    with ProcessPoolExecutor(max_workers=min(4, os.cpu_count() or 1)) as pool:
        results = list(pool.map(check, range(200), chunksize=10))
    assert len(set(results)) == len(results), "two seeds have the same answers"
    print(f"ok, {len(results)} seeds")
