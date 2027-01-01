"""Runs the plan on a temporary PostgreSQL server and keeps only some of its files."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from reader import Database, check_difficulty, solve, user_files

DATABASE = "town_archive"


def run(*command, **options):
    result = subprocess.run(command, capture_output=True, text=True, **options)
    if result.returncode != 0:
        raise RuntimeError(f"{command[0]}: {result.stdout[-1000:]}{result.stderr[-1000:]}")
    return result.stdout


class Session:
    """A connection that stays open. Each call waits until the server has answered."""

    def __init__(self, folder):
        self.process = subprocess.Popen(
            ["psql", "-X", "-q", "-A", "-t", "-v", "ON_ERROR_STOP=1", "-h", folder, "-d", DATABASE],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        # Without sequential scans, a statement only looks at the rows that it needs.
        self("SET enable_seqscan = off; SET enable_bitmapscan = off")

    def __call__(self, text):
        self.process.stdin.write(f"{text}{'' if text.endswith('gset') else ';'}\n\\echo --done--\n")
        self.process.stdin.flush()
        for line in self.process.stdout:
            if line == "--done--\n":
                return
        raise RuntimeError(f"failed: {text[:300]}")

    def close(self):
        self.process.stdin.close()
        self.process.wait(timeout=30)


def start_cluster(folder, next_xid):
    data = f"{folder}/data"
    run("initdb", "-D", data, "-U", "postgres", "-E", "UTF8", "--locale=C", "--no-sync", "-A", "trust")
    # An older server has used many transaction IDs already.
    run("pg_resetwal", "-x", str(next_xid), data)
    Path(data, f"pg_xact/{next_xid // 1048576:04X}").write_bytes(bytes(262144))
    options = ("autovacuum=off", "listen_addresses=''", f"unix_socket_directories='{folder}'", "shared_buffers=32MB",
               "fsync=off", "max_wal_size=64MB", "jit=off", "timezone=UTC")
    run("pg_ctl", "-D", data, "-l", f"{folder}/server.log", "-w", "-o", " ".join(f"-c {option}" for option in options), "start")
    return data


def build(plan, folder):
    """Returns (folder of the evidence, number of the file in the first question)."""
    data = start_cluster(folder, plan["next_xid"])
    environment = {**os.environ, "PGUSER": "postgres", "PGHOST": folder}
    try:
        run("createdb", DATABASE, env=environment)
        os.environ.update(environment)
        sessions = {name: Session(folder) for name in "ab"}
        for text in plan["setup"]:
            sessions["a"](text)
        for catalog in ("pg_class", "pg_attribute", "pg_type"):
            sessions["a"](f"VACUUM FULL {catalog}")
        # Without leftovers, no page has a reason to be cleaned up later.
        sessions["a"]("VACUUM pg_class, pg_attribute, pg_type")
        # As long as this snapshot exists, the server must not remove old row versions.
        holder = Session(folder)
        holder("BEGIN ISOLATION LEVEL REPEATABLE READ; SELECT count(*) FROM pg_am")
        for name, text in plan["steps"]:
            sessions[name](text)
        for session in (*sessions.values(), holder):
            session.close()
    finally:
        run("pg_ctl", "-D", data, "-w", "-m", "fast", "stop")

    base = max(Path(data, "base").iterdir(), key=lambda path: int(path.name) if path.name.isdigit() else 0)
    complete = Path(folder, "complete")
    (complete / "base").mkdir(parents=True)
    shutil.copytree(base, complete / "base" / base.name)
    shutil.copytree(Path(data, "pg_xact"), complete / "pg_xact")
    database = Database(complete)
    evidence = Path(folder, "evidence")
    kept = [f"base/{base.name}/{name}" for name in ("pg_filenode.map", *user_files(database))]
    for name in kept + [f"pg_xact/{path.name}" for path in (complete / "pg_xact").iterdir()]:
        (evidence / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(complete / name, evidence / name)
    return evidence, database.table(plan["subject"]["table"])["relfilenode"]


def prepare(plan, folder):
    """Builds the evidence and solves it. Returns (folder of the evidence, number of the file)."""
    evidence, number = build(plan, folder)
    database, subject = Database(evidence), {**plan["subject"], "file": number}
    found = solve(database, subject)
    if found != plan["answers"]:
        raise AssertionError("the evidence leads to other answers")
    check_difficulty(database, subject)
    return evidence, number
