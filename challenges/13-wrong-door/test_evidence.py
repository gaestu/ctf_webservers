#!/usr/bin/env python3
"""Solves the challenge from the evidence alone and compares the answers."""
import ipaddress
import os
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "report"))
from evidence import create  # noqa: E402

OUTER = re.compile(r'(\S+) - - \[[^]]+\] "[^"]+" (\d+) \d+ "[^"]*" ([0-9a-f]{32})')
INNER = re.compile(r'(\S+) - - \[[^]]+\] "(\S+) (\S+) [^"]+" (\d+) \d+ "([^"]*)" (\S+)')


def solve(files):
    outer = {row[2]: row[0] for row in map(lambda line: OUTER.fullmatch(line).groups(),
                                           files["outer/access.log"].splitlines())}
    inner = [INNER.fullmatch(line).groups() for line in files["inner/access.log"].splitlines()]
    shop = files["shop/shop.log"]

    blocked = re.findall(r"client=(\S+) blocked request=(\w+)", shop)
    assert len(blocked) == 1, "the blocked order is ambiguous"
    seen, identifier = blocked[0]
    address = outer[identifier]
    assert address != seen, "the address in the shop is enough"

    # The outer proxy adds one address, everything before it came from the client.
    with_header = [row for row in inner if ", " in row[4]]
    assert all(row[4].split(", ")[-1] == outer[row[5]] for row in inner if row[5] != "-")

    # No address outside the private ranges belongs to a proxy of the pharmacy.
    private = [ipaddress.ip_network(entry) for entry in ("10.30.0.0/16", "127.0.0.0/8", "fd00::/8")]
    entries = re.findall(r"^set_real_ip_from (\S+);$", files["inner/conf.d/realip.conf"], re.M)
    wide = [entry for entry in entries if not any(
        network.version == ipaddress.ip_network(entry).version and ipaddress.ip_network(entry).subnet_of(network)
        for network in private)]
    assert len(wide) == 1, "the setting is ambiguous"

    accepted = [(client, identifier) for client, identifier in
                re.findall(r"accepted order=\S+ client=(\S+) .* request=(\w{32})$", shop, re.M)]
    wrong = sum(client != outer[identifier] for client, identifier in accepted)

    # Approaches that must fail
    orders = [row for row in with_header if row[1] == "POST"]
    assert len(with_header) != sum(row[0] != row[4].split(", ")[-1] for row in with_header)
    assert wrong not in (len(orders), sum(row[3] == "201" for row in orders),
                         sum(row[0] != row[4].split(", ")[-1] for row in orders))
    return {"address": address, "headers": str(len(with_header)), "setting": f"set_real_ip_from {wide[0]};",
            "orders": str(wrong)}


def check(seed):
    files, answers = create(str(seed))
    assert create(str(seed)) == (files, answers), "the evidence is not reproducible"
    assert solve(files) == answers, f"seed {seed}"
    return tuple(answers.values())


if __name__ == "__main__":
    with ProcessPoolExecutor(max_workers=min(4, os.cpu_count() or 1)) as pool:
        results = list(pool.map(check, range(200), chunksize=10))
    assert len(set(results)) == len(results), "two seeds have the same answers"
    print(f"ok, {len(results)} seeds")
