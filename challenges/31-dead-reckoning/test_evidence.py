#!/usr/bin/env python3
"""Solves the challenge from the exported files alone and compares the answers.

Usage: test_evidence.py [FIRST SEED] [NUMBER OF SEEDS]
"""
import json
import os
import re
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).parent / "report"))
from evidence import create  # noqa: E402

CLF = "%d/%b/%Y:%H:%M:%S"
RELEASE = re.compile(r"([A-Z]{3}U\d{7})")


def seconds(text, pattern):
    return datetime.strptime(text, pattern).replace(tzinfo=timezone.utc).timestamp()


# Each parser returns (incoming, peer, request, size, answered, time, duration).

def nginx(line, name):
    m = re.fullmatch(r'(\S+) - - \[(\S+) \+0000\] "(.*?) HTTP/1.1" (\d+) (\d+) .* host=(\w+)\S* rt=(\S+) rid=\S+', line)
    return m[1] != "127.0.0.1", m[6], m[3], int(m[5]), m[4] != "504", seconds(m[2], CLF) + 0.5, float(m[7])


def apache(line, name):
    m = re.fullmatch(r'(\w+)\S* (\S+) - - \[(\S+) \+0000\] "(.*?) HTTP/1.1" (\d+) (\d+) .* (\d+)', line)
    return m[2] != "127.0.0.1", m[1], m[4], int(m[6]), m[5] != "504", seconds(m[3], CLF) + 0.5, int(m[7]) / 1e6


def haproxy(line, name):
    m = re.fullmatch(r'\S+ \[(\S+)\] (\w+) (\w+)/\S+ \S+/(\d+) (\d+) (\d+) .* "(.*) HTTP/1.1"', line)
    return m[2] == "inbound", m[3], m[7], int(m[6]) - 173, m[5] != "504", seconds(m[1], CLF + ".%f"), int(m[4]) / 1000


def portd_json(line, name):
    entry = json.loads(line)
    request = entry.get("statement") or f"{entry['method']} {entry['path']}"
    return ("target" not in entry, entry.get("target"), request, entry.get("bytes"), "error" not in entry,
            seconds(entry["ts"], "%Y-%m-%dT%H:%M:%S.%fZ"), entry["ms"] / 1000)


def portd_logfmt(line, name):
    entry = {key: value.strip('"') for key, value in re.findall(r'(\w+)=("[^"]*"|\S+)', line)}
    request = entry.get("statement") or f"{entry['method']} {entry['path']}"
    size = int(entry["bytes"]) if "bytes" in entry else None
    return (entry["component"] == "server", entry.get("peer"), request, size, "error" not in entry,
            seconds(entry["ts"], "%Y-%m-%dT%H:%M:%S.%fZ"), int(entry["dur"][:-2]) / 1000)


def portd_syslog(line, name):
    stamp, rest = line[:15], line[15:].split(": ", 1)[1]
    m = re.fullmatch(r'(served|sent) (?:"(.+?)"|(\w+ \S+?))(?: to (\w+))?(:? no answer|)'
                     r'(?::? \d+ (\d+) bytes)? (?:in|after) (\S+) s', rest)
    return (m[1] == "served", m[4], m[2] or m[3], int(m[6]) if m[6] else None, not m[5],
            seconds(f"2026 {stamp}", "%Y %b %d %H:%M:%S") + 0.5, float(m[7]))


def postgres(line, name):
    m = re.fullmatch(r"(\S+ \S+) UTC \[\d+\] \S+ LOG:  duration: (\S+) ms  statement: (.*)", line)
    return True, None, m[3], None, True, seconds(m[1], "%Y-%m-%d %H:%M:%S.%f"), float(m[2]) / 1000


PARSERS = {"nginx 1.28": nginx, "Apache 2.4": apache, "HAProxy 3.2": haproxy, "portd (JSON)": portd_json,
           "portd (logfmt)": portd_logfmt, "portd (syslog)": portd_syslog, "PostgreSQL 17": postgres}


def read(files):
    """Returns the reference and, per service, the start of incoming and outgoing requests by its own clock."""
    text = files["services.txt"]
    reference = re.search(r"The clock of (\w+) is the reference", text)[1]
    incoming, outgoing = {}, {}
    for line in text.split("\n\n")[0].splitlines()[1:]:
        name, software, begins = re.fullmatch(r"(\w+)\s+(\S.*?)\s{2,}(start|end)\s+.*", line).groups()
        incoming[name], outgoing[name] = [], []
        for entry in files[f"{name}.log"].splitlines():
            received, peer, request, size, answered, moment, duration = PARSERS[software](entry, name)
            middle = moment + duration / 2 if begins == "start" else moment - duration / 2
            if received:
                incoming[name].append((middle, request, size))
            else:
                outgoing[name].append((middle, request, size, peer, answered))
    return reference, incoming, outgoing


def compare(incoming, outgoing):
    """Per pair of services: (time of the sender, difference of the clocks) for each call that is unique."""
    samples = defaultdict(list)
    for source, calls in outgoing.items():
        keys = Counter((peer, request, size) for _, request, size, peer, answered in calls if answered)
        for target in {peer for *_, peer, _ in calls}:
            received = defaultdict(list)
            for middle, request, size in incoming[target]:
                received[request, size].append(middle)
            for middle, request, size, peer, answered in calls:
                match = received.get((request, size), [])
                if peer == target and answered and keys[peer, request, size] == 1 and len(match) == 1:
                    samples[source, target].append((middle, match[0] - middle))
        # Both directions, each by the time of the own clock
    for (source, target), values in list(samples.items()):
        samples[source, target] = sorted(values)
    return samples


def line_through(points):
    """Least squares after removing outliers."""
    centre = median(y for _, y in points)
    points = [(x, y) for x, y in points if abs(y - centre) < 8]
    for _ in range(3):
        mx, my = (sum(values) / len(points) for values in zip(*points))
        spread = sum((x - mx) ** 2 for x, _ in points)
        slope = sum((x - mx) * (y - my) for x, y in points) / spread
        points = [(x, y) for x, y in points if abs(y - my - slope * (x - mx)) < 1.5]
    return lambda x: my + slope * (x - mx)


def to_reference(name, moment, samples, reference):
    """Converts a time of one clock into the reference clock, over as few services as possible."""
    todo, seen = [(name, moment)], {name}
    while todo:
        current, now = todo.pop(0)
        if current == reference:
            return now
        for (a, b), values in samples.items():
            other = b if a == current else a if b == current else None
            if other is None or other in seen:
                continue
            if a == current:
                points = [(x, d) for x, d in values if abs(x - now) < 420]
            else:
                points = [(x + d, -d) for x, d in values if abs(x + d - now) < 420]
            seen.add(other)
            todo.append((other, now + line_through(points)(now)))


def steps(values, width=14):
    """Finds the places where the difference of two clocks jumps, with the size of the jump."""
    found = []
    differences = [d for _, d in values]
    best = [(abs(median(differences[i:i + width]) - median(differences[i - width:i])), i)
            for i in range(width, len(values) - width)]
    while best:
        size, index = max(best)
        if size < 40:
            break
        at = values[index][0]
        before = [p for p in values if at - 1000 < p[0] < at - 330]
        after = [p for p in values if at + 330 < p[0] < at + 1000]
        found.append((at, line_through(after)(at) - line_through(before)(at)))
        best = [(s, i) for s, i in best if abs(values[i][0] - at) > 1000]
    return found


def jumps(samples):
    """Returns (time, service, size) for every clock that jumps."""
    events = sorted((at, size, pair) for pair, values in samples.items() for at, size in steps(values))
    groups = []
    for event in events:
        if groups and event[0] - groups[-1][-1][0] < 1500:
            groups[-1].append(event)
        else:
            groups.append([event])
    result = []
    for group in groups:
        common = set.intersection(*(set(pair) for *_, pair in group))
        assert len(common) == 1, "the jump does not belong to one service"
        name = common.pop()
        result.append((group[0][0], name, median(size if pair[1] == name else -size for _, size, pair in group)))
    return result


def solve(files):
    """Returns (answers, answers from the written times alone)."""
    reference, incoming, outgoing = read(files)
    samples = compare(incoming, outgoing)

    sent = Counter((source, peer, request) for source, calls in outgoing.items()
                   for _, request, _, peer, answered in calls if answered and "eleases" in request)
    twice = {RELEASE.search(request)[1] for (_, _, request), count in sent.items() if count > 1}
    assert len(twice) == 1, "not exactly one container was released twice"
    container = twice.pop()
    lines = Counter(found[1] for calls in incoming.values() for _, request, _ in calls
                    if (found := RELEASE.search(request)))

    first = {}
    for name, calls in incoming.items():
        times = sorted(middle for middle, request, _ in calls if container in request)
        gap, index = max((b - a, i) for i, (a, b) in enumerate(zip(times, times[1:]), start=1))
        assert gap > 300, "the two releases overlap in a log"
        first[name] = times[index]
    database = next(name for name in files if "LOG:  duration" in files[name][:300])[:-4]
    fixed = {name: to_reference(name, moment, samples, reference) for name, moment in first.items()}
    order = sorted(fixed, key=fixed.get)
    margin = min(fixed[b] - fixed[a] for a, b in zip(order, order[1:]))
    at, clock, size = min(jumps(samples))

    def result(times, sequence):
        rounded = datetime.fromtimestamp(round(times[database] / 10) * 10, timezone.utc)
        return {"container": container, "origin": sequence[0], "time": f"{rounded:%H:%M:%S}", "clock": clock,
                "jump": str(round(size / 10) * 10), "order": ", ".join(sequence)}

    naive = result(first, sorted(first, key=first.get))
    naive["container"] = lines.most_common(1)[0][0]
    rest = abs((fixed[database] + 5) % 10 - 5), abs((size + 5) % 10 - 5)
    return result(fixed, order), naive, margin, rest


def check(seed):
    started = time.time()
    files, answers = create(str(seed))
    created = time.time() - started
    problems = []
    try:
        found, naive, margin, rest = solve(files)
    except AssertionError as error:
        return seed, [str(error)], answers, {}, 0, (9, 9), created, 0
    problems = [f"{key}: {found[key]} instead of {answers[key]}" for key in answers if found[key] != answers[key]]
    return seed, problems, answers, naive, margin, rest, created, sum(text.count("\n") for text in files.values())


if __name__ == "__main__":
    start, count = (int(value) for value in (sys.argv[1:] + ["0", "60"][len(sys.argv) - 1:]))
    with ProcessPoolExecutor(max_workers=min(4, os.cpu_count() or 1)) as pool:
        results = list(pool.map(check, range(start, start + count)))
    solved = 0
    for seed, problems, *_ in results:
        solved += not problems
        if problems:
            print(f"seed {seed}: {'; '.join(problems)}")
    answers = [tuple(result[2].values()) for result in results]
    assert len(set(answers)) == len(answers), "two seeds have the same answers"
    print(f"solved {solved} of {count} seeds")
    for key in ("container", "origin", "time", "order"):
        print(f"  {key}: the obvious answer is right for {sum(r[3].get(key) == r[2][key] for r in results)} seeds")
    print(f"  smallest distance between two services: {min(r[4] for r in results):.1f} s")
    print(f"  largest distance from a full ten: time {max(r[5][0] for r in results):.1f} s, "
          f"jump {max(r[5][1] for r in results):.1f} s")
    print(f"  {min(r[7] for r in results)} to {max(r[7] for r in results)} lines, "
          f"created in {max(r[6] for r in results):.1f} s at most")
    sys.exit(solved != count)
