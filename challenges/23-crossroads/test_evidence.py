#!/usr/bin/env python3
"""Solves the challenge from the log and the configurations alone and compares the answers."""
import os
import re
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "report"))
from evidence import create  # noqa: E402

LINE = re.compile(r"\w{3} [ \d]\d [\d:]{8} lb1 haproxy\[(\d+)\]: [\d.]+:\d+ \[[^]]+\] fe_web (\S+)/(\S+) "
                  r"(-?\d+)/(-?\d+)/(-?\d+)/(-?\d+)/(\d+) (\d{3}) (\d+) - - (\S\S)(\S\S) "
                  r'(\d+)/(\d+)/(\d+)/(\d+)/(\+?\d) (\d+)/0 "([^"]+)"')


def settings(config):
    """Returns the settings of the health check."""
    words = re.search(r"default-server (.+)", config).group(1).split()
    return dict(zip(words[::2], words[1::2])) | {"check": re.search(r"timeout check (\d+)s", config).group(1)}


def solve(files):
    lines = (files["haproxy.log.1"] + files["haproxy.log"]).splitlines()
    rows, notes = [], []
    for line in lines:
        match = LINE.fullmatch(line)
        rows += [match.groups()] if match else []
        notes += [] if match else [line]
    assert all(re.search(r"\]: (Server bk_shop/\w+ is (UP|DOWN), reason: |Proxy \w+ stopped )", note) for note in notes)
    for row in rows:  # the timers fit together
        timers = [max(int(value), 0) for value in row[3:7]]
        assert sum(timers) <= int(row[7]) and int(row[12]) >= int(row[14]) >= int(row[15])

    orders = [row for row in rows if row[18].startswith("POST /order ")]
    (server, state), count = Counter((row[2], row[10]) for row in orders if row[10] != "--").most_common(1)[0]
    new = next(re.search(r"haproxy\[(\d+)\]", line).group(1) for line in reversed(lines))
    recent = [row for row in orders if row[0] == new]
    assert 7 < len(recent) / sum(row[10] != "--" for row in recent) < 11.5, "it is not about one order in nine"

    # Only one setting of the check makes the balancer slower to react
    before, after = settings(files["haproxy-before.cfg"]), settings(files["haproxy-after.cfg"])
    seconds = {name: int(after[name].rstrip("s")) / int(before[name].rstrip("s")) for name in ("inter", "fall", "check")}
    slower = [name for name, factor in seconds.items() if factor > 1]
    assert slower == ["fall"]
    down = Counter(re.search(r"bk_shop/(\w+) is DOWN", note).group(1) for note in notes if " is DOWN" in note)
    first_new = next(index for index, line in enumerate(lines) if f"haproxy[{new}]" in line)
    assert down[server] > 10 and not any(" is DOWN" in line for line in lines[first_new:])

    sent = [row for row in rows if row[5] != "-1"]
    longest = max(sent, key=lambda row: int(row[4]))
    assert all(row[16] == "0" for row in sent if row[4] == longest[4]), "the longest wait is a pause between two attempts"

    # Shortcuts must fail
    assert Counter(row[2] for row in rows if row[8][0] == "5").most_common(1)[0][0] != server, "most errors 5xx lead to it"
    assert down.most_common(1)[0][0] != server, "the server with the most alerts is the cause"
    assert Counter(row[10] for row in rows if row[10][0] in "cC").total() > 100
    assert max(int(row[4]) for row in rows) > int(longest[4]), "the largest timer is the answer"
    assert count != sum(row[2] == server and row[10] != "--" for row in orders), "every failed order counts"
    return {"server": server, "state": state, "setting": f"{slower[0]} {after[slower[0]]}", "queue": longest[4],
            "orders": str(count)}


def check(seed):
    files, answers = create(str(seed))
    assert seed % 20 or create(str(seed)) == (files, answers), "the evidence is not reproducible"
    assert solve(files) == answers, f"seed {seed}"
    return tuple(answers.values())


if __name__ == "__main__":
    with ProcessPoolExecutor(max_workers=min(4, os.cpu_count() or 1)) as pool:
        results = list(pool.map(check, range(60), chunksize=3))
    assert len(set(results)) == len(results), "two seeds have the same answers"
    assert len({result[1] for result in results}) == 4, "a kind of failure never appears"
    print(f"ok, {len(results)} seeds")
