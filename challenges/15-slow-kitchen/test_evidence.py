#!/usr/bin/env python3
"""Solves the challenge from the log and the structure of the database alone and compares the answers."""
import os
import re
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "report"))
from evidence import create  # noqa: E402

ENTRY = re.compile(r"(?:# Time: (\d+ +[\d:]+)\n)?# User@Host: (.+)\n# Thread_id: (\d+) .+\n# Query_time: ([\d.]+) .+\n"
                   r"# Rows_affected: .+\n(?:use `\w+`;\n)?SET timestamp=(\d+);\n(.+);\n")


def read_log(text):
    """Returns (start, logged, seconds, thread, query) for every entry."""
    entries = text.split("Argument\n", 1)[1]
    rows, position, logged = [], 0, None
    while position < len(entries):
        match = ENTRY.match(entries, position)
        assert match, entries[position:position + 300]
        time, _, thread, seconds, start, query = match.groups()
        logged = datetime.strptime(time, "%y%m%d %H:%M:%S").replace(tzinfo=timezone.utc).timestamp() if time else logged
        rows.append((int(start), int(logged), float(seconds), thread, query))
        position = match.end()
    return rows


def check_log(rows):
    busy = {}
    for start, logged, seconds, thread, _ in sorted(rows):
        assert 0 <= logged - start - int(seconds) <= 1, "the times of an entry do not fit together"
        assert busy.get(thread, 0) <= start + 1, "a connection runs two queries at once"
        busy[thread] = start + seconds
    assert [row[1] for row in rows] == sorted(row[1] for row in rows)


def solve(log, database):
    rows, kinds = read_log(log), defaultdict(list)
    check_log(rows)
    for row in rows:
        kinds[re.sub(r"'[^']*'|\b\d+\b", "?", row[4])].append(row)
    total = {kind: sum(row[2] for row in entries) for kind, entries in kinds.items()}
    first, second, third, *_ = sorted(total, key=total.get, reverse=True)
    assert total[first] > 1.5 * total[second] > 1.5 * 1.2 * total[third], "the order is not clear"
    # Wrong approaches: the slowest entry, the slowest average, the most frequent kind.
    assert max(rows, key=lambda row: row[2])[4] not in (row[4] for row in kinds[first] + kinds[second])
    assert max(kinds, key=lambda kind: total[kind] / len(kinds[kind])) not in (first, second)
    assert max(kinds, key=lambda kind: len(kinds[kind])) not in (first, second)

    indexes = {(table, column): name for name, table, column in
               re.findall(r"^CREATE INDEX (\w+) ON (\w+) \((\w+)\);", database, re.M)}
    keys = set(indexes) | set(re.findall(r"^CREATE TABLE (\w+) \((\w+) int PRIMARY KEY", database, re.M))
    assert len(set(indexes.values())) == len(indexes)
    tables = {alias: table for table, alias in re.findall(r"(?:FROM|JOIN) (\w+) (\w)\b", first)}
    joined, alias, column = re.search(r"JOIN (\w+) \w ON (\w)\.(\w+) =", first).groups()
    outer = re.search(r"WHERE (\w)\.(\w+) = ", first).groups()
    assert (tables[outer[0]], outer[1]) in keys and (joined, column) not in keys

    table = re.search(r"FROM (\w+)", second)[1]
    function, column = re.search(r"WHERE ([A-Z_]+)\((\w+)", second).groups()
    begin = min(kinds[first])
    assert begin[1] != begin[0], "the wrong time is accepted"
    return {"entries": str(len(kinds[first])), "table": tables[alias], "index": indexes[table, column],
            "function": function, "time": f"{datetime.fromtimestamp(begin[0], timezone.utc):%H:%M:%S}"}


def check(seed):
    files, answers = create(str(seed))
    assert create(str(seed)) == (files, answers), "the evidence is not reproducible"
    assert solve(files["evidence/slow.log"], files["data/restaurant.sql"]) == answers, f"seed {seed}"
    return tuple(answers.values())


if __name__ == "__main__":
    with ProcessPoolExecutor(max_workers=min(4, os.cpu_count() or 1)) as pool:
        results = list(pool.map(check, range(100), chunksize=5))
    assert len(set(results)) == len(results), "two seeds have the same answers"
    print(f"ok, {len(results)} seeds")
