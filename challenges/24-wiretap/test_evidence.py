#!/usr/bin/env python3
"""Solves the challenge from the recording alone and compares the answers."""
import json
import os
import re
import struct
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "report"))
from evidence import create  # noqa: E402

FACTORS = {"C": (0.1, 0), "F": (0.18, 32), "%": (0.1, 0), "m/s": (0.1, 0), "mph": (0.223694, 0)}


def packets(data):
    """Yields (frame number, time, source, target, flags, payload)."""
    position, number = 24, 0
    while position < len(data):
        seconds, micros, length, _ = struct.unpack_from("<IIII", data, position)
        frame, position, number = data[position + 16:position + 16 + length], position + 16 + length, number + 1
        ip = frame[14:]
        tcp = ip[20:struct.unpack_from("!H", ip, 2)[0]]
        source, target = struct.unpack_from("!HH", tcp)
        yield (number, seconds + micros / 1e6, (".".join(map(str, ip[12:16])), source),
               (".".join(map(str, ip[16:20])), target), tcp[13], tcp[(tcp[12] >> 4) * 4:])


def row_of(payload):
    """The columns of the first data row in an answer of PostgreSQL."""
    position = 0
    while position < len(payload):
        kind, length = payload[position:position + 1], struct.unpack_from("!I", payload, position + 1)[0]
        if kind == b"D":
            body, values, offset = payload[position + 5:position + 1 + length], [], 2
            for _ in range(struct.unpack_from("!H", body)[0]):
                size = struct.unpack_from("!I", body, offset)[0]
                values.append(body[offset + 4:offset + 4 + size].decode())
                offset += 4 + size
            return values
        position += 1 + length
    return None


def parameters(payload):
    """The values of the bind message in a query."""
    bind = payload[1 + struct.unpack_from("!I", payload, 1)[0]:]
    count, offset, values = struct.unpack_from("!H", bind, 9)[0], 11, []
    for _ in range(count):
        size = struct.unpack_from("!I", bind, offset)[0]
        values.append(bind[offset + 4:offset + 4 + size].decode())
        offset += 4 + size
    return values


def solve(data):
    requests, queries, waiting, established, resets = [], [], {}, set(), []
    for number, time, source, target, flags, payload in packets(data):
        if flags & 2 and flags & 16:
            established.add((target, source))
        if flags & 4:
            opener = next(((a, b) for a, b in ((source, target), (target, source)) if (a, b) in established), None)
            resets.append((opener, source))
        if not payload:
            continue
        if target[1] == 3000:
            head = payload.decode()
            waiting[source] = entry = {"time": time, "path": head.split()[1],
                                       "id": re.search(r"X-Request-ID: (\S+)", head)[1]}
            requests.append(entry)
        elif source[1] == 3000:
            waiting.pop(target).update(end=time, status=int(payload.split()[1]),
                                       body=payload.partition(b"\r\n\r\n")[2].decode())
        elif target[1] == 5432 and payload[:1] == b"P":
            waiting[source] = entry = {"frame": number, "time": time, "sql": payload[6:payload.index(b"\0", 6)].decode(),
                                       "values": parameters(payload)}
            queries.append(entry)
        elif source[1] == 5432 and target in waiting:
            waiting.pop(target)["row"] = row_of(payload)

    numbers = {query["values"][0]: query["row"][0] for query in queries
               if "FROM stations" in query["sql"] and query.get("row")}
    wrong, steps = [], defaultdict(list)
    for request in requests:
        if request.get("status") != 200 or "/current" not in request["path"]:
            continue
        reply = json.loads(request["body"])
        readings = [query for query in queries if "FROM readings" in query["sql"]
                    and request["time"] < query["time"] < request["end"]]
        own = [query for query in readings if query["values"] == [numbers[reply["station"]], reply["quantity"]]]
        assert len(own) == 1, "the query of a request is ambiguous"
        factor, offset = FACTORS[reply["unit"]]
        if abs(int(own[0]["row"][0]) * factor + offset - float(reply["value"])) > 0.0501:
            wrong.append((request, own[0], reply["value"], readings))
        if reply["unit"] == "C":
            steps[reply["station"], reply["quantity"]].append((float(reply["value"]), request["id"]))
    assert len(wrong) == 1, "there is not exactly one wrong value"
    request, query, value, readings = wrong[0]

    # Wrong approaches: the most unusual value, and the next or the last query in time
    highest = max((pair for pairs in steps.values() for pair in pairs))
    assert highest[1] != request["id"], "the wrong value is the most unusual one"
    assert query not in (readings[0], readings[-1]), "the query is simply the nearest one"

    broken = [reset for reset in resets if reset[0]]
    assert len(broken) == 1 and len(resets) > 5, "the reset is ambiguous or too easy to see"
    opener = broken[0][0][0]
    return {"request": request["id"], "query": str(query["frame"]), "stored": query["row"][0], "shown": value,
            "connection": f"{opener[0]}:{opener[1]}", "side": broken[0][1][0]}


def check(seed):
    files, answers = create(str(seed))
    assert create(str(seed)) == (files, answers), "the evidence is not reproducible"
    assert len(files["capture.pcap"]) < 20_000_000, "the recording is too large"
    assert solve(files["capture.pcap"]) == answers, f"seed {seed}"
    return tuple(answers.values())


if __name__ == "__main__":
    with ProcessPoolExecutor(max_workers=min(4, os.cpu_count() or 1)) as pool:
        results = list(pool.map(check, range(100), chunksize=5))
    assert len(set(results)) == len(results), "two seeds have the same answers"
    print(f"ok, {len(results)} seeds")
