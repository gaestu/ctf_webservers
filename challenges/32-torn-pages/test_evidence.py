#!/usr/bin/env python3
"""Solves the challenge from the surviving files alone and compares the answers.

The files need a PostgreSQL server, so the test runs in the image of the service
"archive". Afterwards, the complete server starts again and confirms the answers
that SQL can give.
"""
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE / "report"), str(HERE / "archive")]


VERSIONS = """
CREATE EXTENSION pageinspect;
CREATE FUNCTION versions(name text, key bytea, field integer)
RETURNS TABLE (place tid, next tid, created text, deleted text, value bytea) LANGUAGE sql AS $$
  SELECT format('(%s,%s)', page, lp)::tid, t_ctid, pg_xact_status(t_xmin::text::xid8),
         CASE WHEN t_xmax <> '0' AND t_infomask & 128 = 0 THEN pg_xact_status(t_xmax::text::xid8) END, parts[field]
    FROM generate_series(0, pg_relation_size(name) / 8192 - 1) AS page, heap_page_items(get_raw_page(name, page::integer)),
         tuple_data_split(name::regclass, t_data, t_infomask, t_infomask2, t_bits) AS parts
   WHERE lp_flags = 1 AND parts[1] = key $$;
"""


def ask_server(folder, subject, number):
    """What the real server says about its own data. It knows old versions through the extension pageinspect."""
    from build import DATABASE, run
    data = f"{folder}/data"

    def sql(text):
        return run("psql", "-X", "-qAt", "-v", "ON_ERROR_STOP=1", "-h", folder, "-U", "postgres", "-d", DATABASE,
                   "-c", text).strip()

    run("pg_ctl", "-D", data, "-l", f"{folder}/server.log", "-w", "-o",
        f"-c autovacuum=off -c listen_addresses='' -c unix_socket_directories='{folder}'", "start")
    try:
        sql(VERSIONS)
        holding, payment = ("'\\x" + struct.pack("<i", subject[key]).hex() + "'" for key in ("holding", "payment"))
        return {
            "table": sql(f"SELECT relname FROM pg_class WHERE relfilenode = {number}"),
            # The first byte is the length of the text.
            "shelf": sql(f"""WITH v AS (SELECT * FROM versions('holdings', {holding}, 9))
                SELECT convert_from(substr(old.value, 2), 'UTF8') FROM v AS old JOIN v AS new ON old.next = new.place
                 WHERE old.place <> new.place AND new.created = 'committed' AND new.deleted IS DISTINCT FROM 'committed'"""),
            "amount": sql(f"SELECT value FROM versions('payments', {payment}, 5) WHERE created = 'aborted'"),
            "digest": sql(f"SELECT encode(sha256(convert_to(body, 'UTF8')), 'hex') FROM documents "
                          f"WHERE id = {subject['document']}"),
            "rows": sql("SELECT count(*) FROM loans"),
            "fees": sql("SELECT sum(fee) FROM loans"),
        }
    finally:
        run("pg_ctl", "-D", data, "-w", "-m", "fast", "stop")


def check(seed):
    from build import build
    from evidence import create
    from reader import Database, check_difficulty, numeric, solve
    files, answers = create(str(seed))
    # In a new process, because the order of a set differs between processes
    again = subprocess.run([sys.executable, "-c", "import sys, evidence; print(evidence.create(sys.argv[1]))", str(seed)],
                           cwd=HERE / "report", check=True, capture_output=True, text=True).stdout
    assert again == f"{(files, answers)}\n", "the plan is not reproducible"
    plan = json.loads(files["plan.json"])
    with tempfile.TemporaryDirectory() as folder:
        evidence, number = build(plan, folder)
        subject = {"file": number, **{key: plan["subject"][key] for key in ("holding", "payment", "document")}}
        database = Database(evidence)
        found = solve(database, subject)
        assert found == answers, f"seed {seed}: {found} instead of {answers}"
        check_difficulty(database, subject)

        # Old rows do not contain the fee, so adding up the stored values is not enough.
        stored = [database.value(raw["fee"], columns["fee"]) for row, raw, columns in database.versions("loans")
                  if database.visible(row) and row.count == len(database.columns_of(database.table("loans")["oid"]))]
        assert 0 < len(stored) < int(answers["rows"]) and sum(stored) != Decimal(answers["fees"]), "a wrong sum works"

        server = ask_server(folder, subject, number)
        raw = bytes.fromhex(server["amount"][2:])
        server["amount"] = str(numeric(raw[1:]))
        assert server == answers, f"seed {seed}: the server says {server}"
    return tuple(answers.values())


if __name__ == "__main__":
    if not shutil.which("initdb"):
        image = subprocess.run(["docker", "build", "-q", HERE / "archive"], check=True, capture_output=True, text=True).stdout
        sys.exit(subprocess.run(["docker", "run", "--rm", "--network=none", "--read-only", "--tmpfs=/tmp",
                                 "--env=PYTHONDONTWRITEBYTECODE=1", f"--volume={HERE}:/lab:ro", image.strip(),
                                 "python3", "/lab/test_evidence.py", *sys.argv[1:]]).returncode)
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 50
    with ProcessPoolExecutor(max_workers=min(4, os.cpu_count() or 1)) as pool:
        results = list(pool.map(check, range(count)))
    assert len(set(results)) == len(results), "two seeds have the same answers"
    print(f"ok, {len(results)} seeds")
