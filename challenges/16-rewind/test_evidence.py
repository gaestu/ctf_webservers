#!/usr/bin/env python3
"""Solves the challenge from the backup, the log and the database alone and compares the answers."""
import os
import re
import subprocess
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "report"))
from evidence import create, subject  # noqa: E402

START = re.compile(r"(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d{3}) UTC \[(\d+)\] (?:(\S+)@\S+ )?([A-Z]+):  (.*)", re.DOTALL)
UPDATE = re.compile(r"UPDATE accounts SET balance = (?:balance ([+-]) )?([\d.]+) WHERE (id|kind) = (.+)")


def table(dump, name):
    """The rows of one COPY block."""
    block = re.search(rf"^COPY public\.{name} \(([^)]+)\) FROM stdin;\n(.*?)^\\\.$", dump, re.DOTALL | re.MULTILINE)
    columns = block[1].split(", ")
    return [dict(zip(columns, line.split("\t"))) for line in block[2].splitlines()]


def entries(log):
    """Yields (time, process, severity, text) and puts continued lines and parameters together."""
    records = []
    for line in log.splitlines():
        if line.startswith("\t"):
            records[-1][3] += "\n" + line[1:]
        else:
            time, process, _, severity, text = START.fullmatch(line).groups()
            records.append([datetime.fromisoformat(time + "+00:00"), process, severity, text])
    for index, (time, process, severity, text) in enumerate(records):
        if text.startswith("execute <unnamed>: "):
            assert records[index + 1][1] == process and records[index + 1][3].startswith("Parameters: ")
            for number, value in re.findall(r"(\$\d+) = '([^']*)'", records[index + 1][3]):
                text = text.replace(number, value)
        text = re.sub(r"^(statement|execute <unnamed>): ", "", text).rstrip(";")
        yield time, process, severity, re.sub(r"\s+", " ", text)


def transactions(log):
    """Returns (committed, undone). Each transaction is (begin, end, process, changes)."""
    committed, undone, active, failed = [], [], {}, set()
    for time, process, severity, text in entries(log):
        if severity == "LOG" and text == "BEGIN":
            active[process] = [time, []]
            failed.discard(process)
        elif severity == "ERROR":
            failed.add(process)
            active[process][1].pop()
        elif text.startswith("SAVEPOINT "):
            active[process][1].append(text)
        elif text.startswith("ROLLBACK TO "):
            changes = active[process][1]
            position = changes.index(text.replace("ROLLBACK TO ", ""))
            undone += [(process, change) for change in changes[position + 1:]]
            del changes[position + 1:]
        elif text in ("COMMIT", "ROLLBACK") or severity == "FATAL":
            begin, changes = active.pop(process)
            changes = [change for change in changes if isinstance(change, tuple)]
            if text == "COMMIT" and process not in failed:
                committed.append((begin, time, process, changes))
            else:
                undone += [(process, change) for change in changes]
        elif severity == "LOG" and text.startswith("UPDATE accounts"):
            active[process][1].append(UPDATE.fullmatch(text).groups())
    assert not active
    return committed, undone


def targets(change, kinds):
    _, _, column, value = change
    return [number for number in kinds if (number if column == "id" else f"'{kinds[number]}'") == value]


def apply(balances, change, kinds):
    """Changes the balances and returns {account: difference}."""
    sign, amount, *_ = change
    result = {}
    for number in targets(change, kinds):
        new = Decimal(amount) if sign is None else balances[number] + Decimal(sign + amount)
        result[number], balances[number] = new - balances[number], new
    return result


def solve(files, account, moment):
    backup = next(text for name, text in files.items() if "backup" in name)
    log = next(text for name, text in files.items() if name.endswith(".log"))
    database = files["database/20-club.sql"]
    rows = table(backup, "accounts")
    kinds = {row["id"]: row["kind"] for row in rows}
    balances = {row["id"]: Decimal(row["balance"]) for row in rows}
    opening = balances[account]
    committed, undone = transactions(log)

    booked = Counter()
    old = {row["id"] for row in table(backup, "journal")}
    new = [row for row in table(database, "journal") if row["id"] not in old]
    for row in new:
        booked[row["account_id"], Decimal(row["amount"])] += 1
    made, processes = Counter(), {}
    balance, naive = opening, {}
    for begin, end, process, changes in committed:
        for change in changes:
            for number, amount in apply(balances, change, kinds).items():
                made[number, amount] += 1
                processes[number, amount] = process
        if end <= moment:
            balance = balances[account]
    missing = list((made - booked).items())
    assert len(missing) == 1 and missing[0][1] == 1 and not booked - made, "not exactly one change is unbooked"
    assert made[missing[0][0]] == 1, "the unbooked change is ambiguous"

    lost = [change for _, change in undone if account in targets(change, kinds)]
    assert len(lost) == 1 and lost[0][0], "not exactly one change of the account was undone"
    current = {row["id"]: Decimal(row["balance"]) for row in table(database, "accounts")}
    altered = [number for number in balances if current[number] != balances[number]]
    assert len(altered) == 1, "not exactly one balance was altered"

    # Wrong approaches must not lead to the right balance.
    naive["journal"] = opening + sum(Decimal(row["amount"]) for row in new if row["account_id"] == account
                                     and datetime.fromisoformat(row["booked_at"]) <= moment)
    everything = [(time, UPDATE.fullmatch(text).groups()) for time, _, severity, text in entries(log)
                  if severity == "LOG" and text.startswith("UPDATE accounts") and time <= moment]
    naive["all"] = opening + sum(Decimal(change[0] + change[1]) for _, change in everything
                                 if account in targets(change, kinds))
    naive["undone"] = naive["journal"] + Decimal(lost[0][0] + lost[0][1])
    naive["no fee"] = balance + sum(Decimal(change[1]) for _, change in everything if change[2] == "kind")
    naive["final"], naive["opening"] = balances[account], opening
    assert balance not in naive.values(), f"a wrong approach works: {naive}"

    processes_open = [sum(begin < other[0] < end for other in committed) for begin, end, *_ in committed]
    assert sum(map(bool, processes_open)) > 20, "the sessions hardly overlap"
    return {
        "balance": str(balance),
        "undone": str(Decimal(lost[0][0] + lost[0][1])),
        "session": processes[missing[0][0]],
        "account": altered[0],
        "difference": str(current[altered[0]] - balances[altered[0]]),
    }


def check(seed):
    files, answers = create(str(seed))
    # In a new process, because the order of a set differs between processes
    again = subprocess.run([sys.executable, "-c", "import sys, evidence; print(evidence.create(sys.argv[1]))", str(seed)],
                           cwd=Path(__file__).parent / "report", check=True, capture_output=True, text=True).stdout
    assert again == f"{(files, answers)}\n", "the evidence is not reproducible"
    about = subject(str(seed))
    moment = datetime.fromisoformat(f"{about['date']} {about['time']}+00:00")
    assert solve(files, str(about["account"]), moment) == answers, f"seed {seed}"
    return tuple(answers.values())


if __name__ == "__main__":
    with ProcessPoolExecutor(max_workers=min(4, os.cpu_count() or 1)) as pool:
        results = list(pool.map(check, range(200), chunksize=10))
    assert len(set(results)) == len(results), "two seeds have the same answers"
    print(f"ok, {len(results)} seeds")
