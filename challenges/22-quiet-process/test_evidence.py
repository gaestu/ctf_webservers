#!/usr/bin/env python3
"""Solves the challenge from the jobs and the state of the processes and compares the answers.

The plan contains what participants see in /proc: program, command line,
environment, open files and port of each process.
"""
import json
import os
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE / "report"))
from evidence import create  # noqa: E402

CAPACITY = 12 * 1024 * 1024  # size of /var/log/news in docker-compose.yml


def solve(files):
    processes = json.loads(files["plan.json"])
    installed = set((HERE / "shell/programs.txt").read_text().split())
    assert {process["program"] for process in processes} <= installed, "a program is missing in the image"

    deleted = [(file["size"], process["program"], file["first"]) for process in processes for file in process["files"]
               if file["deleted"]]
    size, holder, line = max(deleted)
    assert len(deleted) > 3 and size > 50 * sorted(deleted)[-2][0], "the large file does not stand out"
    used = sum(file["size"] for process in processes for file in process["files"])
    assert CAPACITY * 0.75 < used < CAPACITY * 0.98, "the disk is not nearly full"

    def shown(process):
        return re.split(r"[: ]", process["arguments"][0].rpartition("/")[2])[0]
    odd = [process for process in processes if shown(process) != process["program"]]
    assert len(odd) == 1, "the disguised process is ambiguous"
    ports = [process["port"] for process in processes if process["port"]]
    assert len(set(ports)) == len(ports) > 4 and not {7681, 8080} & set(ports)

    # The jobs set two variables, the crontab sets the third one
    environment, matches, similar = odd[0]["environment"], [], 0
    for slot, name in re.findall(r"guest SLOT=(\d) /srv/news/jobs/(\S+)", files["etc/crontab"]):
        desk, queue = re.search(r"DESK=(\S+) QUEUE=(\S+)", files[f"jobs/{name}"]).groups()
        equal = [desk == environment["DESK"], queue == environment["QUEUE"], slot == environment["SLOT"]]
        matches += [name] if all(equal) else []
        similar += sum(equal) == 2
    assert len(matches) == 1 and similar >= 3, "the job is ambiguous or too easy to find"
    return {"holder": holder, "line": line, "program": odd[0]["program"], "port": str(odd[0]["port"]), "job": matches[0]}


def check(seed):
    files, answers = create(str(seed))
    assert create(str(seed)) == (files, answers), "the evidence is not reproducible"
    assert solve(files) == answers, f"seed {seed}"
    assert answers["holder"] != answers["program"]
    visible = "".join(text for name, text in files.items() if name != "plan.json")
    assert not any(answers[key] in visible for key in ("holder", "line", "program", "port")), "a file states an answer"
    return tuple(answers.values())


if __name__ == "__main__":
    with ProcessPoolExecutor(max_workers=min(4, os.cpu_count() or 1)) as pool:
        results = list(pool.map(check, range(500), chunksize=20))
    assert len(set(results)) == len(results), "two seeds have the same answers"
    print(f"ok, {len(results)} seeds")
