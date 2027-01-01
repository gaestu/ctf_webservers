#!/usr/bin/env python3
"""Solves the challenge from the logs alone and compares the answers."""
import json
import os
import re
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).parent / "report"))
from evidence import create  # noqa: E402

ENTRY = re.compile(r"(\S+ \S+) UTC \[(\d+)\] \S+ xid=(\d+) (\w+):  (.*)")
CHANGE = re.compile(r"(?:UPDATE|DELETE FROM) (\w+) .*WHERE \w+ = \$(\d)")


def parse_database(text):
    """Returns the transactions and the process of each client port."""
    transactions, current, ports, opened = [], {}, {}, {}
    for line in text.splitlines():
        stamp, pid, _, level, message = ENTRY.fullmatch(line).groups()
        time = datetime.fromisoformat(stamp)
        if match := re.match(r"connection received: .* port=(\d+)", message):
            ports[int(match[1])], opened[int(match[1])] = pid, time
        elif message == "statement: BEGIN":
            current[pid] = {"begin": time, "pid": pid, "statements": []}
        elif message in ("statement: COMMIT", "statement: ROLLBACK"):
            transactions.append(current.pop(pid) | {"end": time, "committed": message.endswith("COMMIT")})
        elif message.startswith("execute "):
            current[pid]["statements"].append([message.partition(": ")[2], []])
        elif level == "DETAIL" and message.startswith("Parameters: "):
            current[pid]["statements"][-1][1] = re.findall(r"\$\d+ = '([^']*)'", message)
    return transactions, ports, opened


def find(requests, port, begin, end, offset):
    """Requests that used the connection during the whole transaction."""
    shift, slack = timedelta(seconds=offset), timedelta(milliseconds=2)
    return [request for request in requests if request.get("db_port") == port
            and request["end"] - timedelta(milliseconds=request["duration_ms"]) - slack <= begin + shift
            and end + shift <= request["end"] + slack]


def solve(files):
    lot, euros = re.search(r"Lot (\d+), accepted bid of EUR ([\d,.]+)", files["complaint.txt"]).groups()
    amount = euros.replace(",", "")
    transactions, ports, opened = parse_database(files["database/postgresql.log"])
    bids = [(transaction, values) for transaction in transactions for sql, values in transaction["statements"]
            if sql.startswith("INSERT INTO bids") and values[0] == lot and values[2] == amount]
    assert len(bids) == 3 and not bids[0][0]["committed"], "the first bid with this amount is the right one"
    committed = [transaction for transaction, _ in bids if transaction["committed"]]
    assert len(committed) == 1, "the bid is ambiguous"
    bid = committed[0]

    records = []
    for sql, values in bid["statements"]:
        if match := CHANGE.match(sql):
            records.append(f"{match[1]}:{values[int(match[2]) - 1]}")
    assert len(records) == 1 and records[0] != f"lots:{lot}"

    entries = [json.loads(line) for line in files["application/app.log"].splitlines()]
    for entry in entries:
        entry["end"] = datetime.fromisoformat(entry["time"]).replace(tzinfo=None)
    differences = [(entry["end"] - opened[entry["local_port"]]).total_seconds() for entry in entries
                   if entry["msg"] == "database connection opened"]
    assert len(differences) > 10 and max(differences) - min(differences) < 0.1
    offset = round(median(differences))
    assert abs(offset) > 10

    port = next(port for port, pid in ports.items() if pid == bid["pid"])
    requests = [entry for entry in entries if entry["msg"] == "request"]
    matching = find(requests, port, bid["begin"], bid["end"], offset)
    assert len(matching) == 1, "the request is ambiguous"
    request = matching[0]
    assert (request["route"], request["status"]) == ("/api/bids", 201)
    wrong = [other for other in requests if other.get("db_port") == port and other["route"] == "/api/bids"
             and abs((other["end"] - bid["end"]).total_seconds()) < 0.5]
    assert wrong and request not in wrong, "the offset of the clock does not matter"
    same_second = [transaction for transaction in transactions if transaction["committed"]
                   and abs((transaction["begin"] - bid["begin"]).total_seconds()) < 1
                   and any(sql.startswith("INSERT INTO bids") for sql, _ in transaction["statements"])]
    assert len(same_second) >= 3

    logins = [entry for entry in entries if entry["msg"] in ("login", "logout")
              and entry["session"] == request["session"]]
    before = [entry for entry in logins if entry["end"] < request["end"]]
    assert before[-1]["msg"] == "login"
    account = before[-1]["account"]
    assert account not in (logins[0]["account"], logins[-1]["account"]) or len({e["account"] for e in logins}) > 2

    clients = defaultdict(list)
    for line in files["proxy/access.log"].splitlines():
        clients[line.rpartition(" id=")[2]].append(line.split()[0])
    assert len(clients[request["request_id"]]) == 1
    client = clients[request["request_id"]][0]
    assert client not in clients[before[-1]["request_id"]], "the login came from the same address"
    second = (bid["end"] + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%S")
    identifiers = {line.rpartition(" id=")[2] for line in files["proxy/access.log"].splitlines()
                   if f'[{second}+02:00] "POST /api/bids ' in line and '" 201 ' in line}
    assert sum(other["request_id"] in identifiers and other["db_port"] == port for other in requests
               if "db_port" in other) >= 2, "the time in the proxy log is enough"
    return {"request": request["request_id"], "account": account, "client": client, "process": bid["pid"],
            "record": records[0]}


def check(seed):
    files, answers = create(str(seed))
    if seed % 10 == 0:
        assert create(str(seed)) == (files, answers), "the evidence is not reproducible"
    assert solve(files) == answers, f"seed {seed}"
    return tuple(answers.values())


if __name__ == "__main__":
    with ProcessPoolExecutor(max_workers=min(4, os.cpu_count() or 1)) as pool:
        results = list(pool.map(check, range(100), chunksize=5))
    assert len(set(results)) == len(results), "two seeds have the same answers"
    print(f"ok, {len(results)} seeds")
