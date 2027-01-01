#!/usr/bin/env python3
"""Solves the challenge from the binary logs alone and compares the answers.

The logs need a MariaDB server, so the test runs in the image of the report service.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "report"))

EVENT = re.compile(r"^#(\d{6}\s+\d+:\d\d:\d\d) server id .*?\t(\w+)")


def decode(path):
    text = subprocess.run(["mariadb-binlog", "--base64-output=DECODE-ROWS", "-vv", path], check=True,
                          capture_output=True, text=True, env={**os.environ, "TZ": "UTC"}).stdout
    time, rows, statement = None, [], ""
    for line in text.splitlines():
        event = EVENT.match(line)
        if event:
            time = datetime.strptime(event[1], "%y%m%d %H:%M:%S")
            if event[2] == "GTID":
                rows = []
            elif event[2] == "Xid":
                yield "transaction", time, rows
        elif match := re.match(r"### (INSERT INTO|UPDATE|DELETE FROM) `museum`\.`(\w+)`", line):
            rows.append({"time": time, "table": match[2], "WHERE": [], "SET": []})
        elif line in ("### WHERE", "### SET"):
            image = rows[-1][line[4:]]
        elif match := re.match(r"###   @(\d+)=(.*) /\* \w+(?:\([^)]*\))? meta=", line):
            image.append(None if match[2] == "NULL" else match[2].strip("'"))
            assert len(image) == int(match[1])
        elif line.startswith("ALTER TABLE"):
            yield "structure", time, line


def solve(folder, number):
    schema = Path(folder, "museum-schema.sql").read_text()
    table = re.search(r"CREATE TABLE `artworks` \((.*?)\n\)", schema, re.DOTALL)[1]
    columns = re.findall(r"^  `(\w+)`", table, re.MULTILINE)
    entries = [entry for name in sorted(path.name for path in Path(folder).glob("museum-bin.*"))
               for entry in decode(str(Path(folder, name)))]
    change = [index for index, entry in enumerate(entries) if entry[0] == "structure"]
    assert len(change) == 1 and "artworks" in entries[change[0]][2]

    def changes(part):
        return [(entry, row) for entry in part if entry[0] == "transaction" for row in entry[2]
                if row["table"] == "artworks" and row["SET"][1] == number]

    before, after = changes(entries[:change[0]]), changes(entries[change[0]:])
    # The structure file is newer than the change. The value tells which column was the owner before.
    owner = after[0][1]["WHERE"][columns.index("owner")]
    places = [index for index, value in enumerate(before[-1][1]["SET"]) if value == owner]
    assert len(places) == 1, "the owner column is ambiguous"
    place = places[0]
    assert all(row["SET"][columns.index("owner")] == owner for _, row in after)
    steps = [(entry, row) for entry, row in before if row["WHERE"][place] != row["SET"][place]]
    assert len(steps) == 2, "the owner did not change twice"
    (first, interim), (last, final) = steps
    assert interim["SET"][place] == final["WHERE"][place]
    assert 0 < (final["time"] - interim["time"]).total_seconds() < 15
    assert interim["SET"][columns.index("owner")] != interim["SET"][place], "the newer structure fits by accident"
    assert before[0][1]["WHERE"][columns.index("owner")] != interim["WHERE"][place], "the wrong column works"
    assert last[1] != final["time"], "the time of the commit works"
    others = [row["SET"][1] for row in last[2] if row["table"] == "artworks" and row["SET"][1] != number]
    return {
        "previous": interim["WHERE"][place],
        "interim": interim["SET"][place],
        "time": f"{final['time']:%Y-%m-%d %H:%M:%S}",
        "others": ", ".join(sorted(others)),
        "editor": final["SET"][-1],
    }


def check(seed):
    from evidence import compose, create, script, subject
    files, answers = create(str(seed))
    # In a new process, because the order of a set differs between processes
    command = "import sys, evidence; print(evidence.script(sys.argv[1]), evidence.compose(sys.argv[1])[3:])"
    again = subprocess.run([sys.executable, "-c", command, str(seed)], cwd=HERE / "report", check=True,
                           capture_output=True, text=True).stdout
    assert again == f"{script(str(seed))} {compose(str(seed))[3:]}\n", "the changes are not reproducible"
    with tempfile.TemporaryDirectory() as folder:
        for name, data in files.items():
            Path(folder, name).write_bytes(data)
        assert solve(folder, subject(str(seed))["number"]) == answers, f"seed {seed}"
    return tuple(answers.values())


if __name__ == "__main__":
    if not shutil.which("mariadbd"):
        image = subprocess.run(["docker", "build", "-q", HERE / "report"], check=True, capture_output=True, text=True).stdout
        sys.exit(subprocess.run(["docker", "run", "--rm", "--network=none", "--read-only", "--tmpfs=/tmp",
                                 "--env=PYTHONDONTWRITEBYTECODE=1", f"--volume={HERE}:/lab:ro", image.strip(),
                                 "python", "/lab/test_evidence.py"]).returncode)
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(check, range(50)))
    assert len(set(results)) == len(results), "two seeds have the same answers"
    print(f"ok, {len(results)} seeds")
