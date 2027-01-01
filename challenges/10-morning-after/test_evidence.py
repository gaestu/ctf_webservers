#!/usr/bin/env python3
"""Solves the challenge from the copy of the server alone and compares the answers."""
import base64
import gzip
import hashlib
import os
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "report"))
from evidence import create  # noqa: E402

REQUEST = re.compile(r'(\S+) - - \[([^]]+)\] "((\S+) (\S+) [^"]+)" (\d+) \d+ "[^"]*" "[^"]*"')
SIGN_IN = re.compile(r"(\w{3} [ \d]\d [\d:]{8}) \S+ sshd\[\d+\]: Accepted \S+ for (\S+) from (\S+) port \d+ ssh2(?:: ED25519 (\S+))?")
WEB = "/var/www/"


def parse(text):
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def solve(files):
    before = {line.split()[3]: line.split() for line in files["filelist-before.txt"].content.decode().splitlines()[1:]}
    after = {line.split()[5]: line.split() for line in files["filelist-after.txt"].content.decode().splitlines()[1:]}
    content = {name.removeprefix("server"): file.content for name, file in files.items()
               if name.startswith("server/") and not file.link}
    assert set(content) == {path for path, row in after.items() if not row[0].startswith("l")}, "the file list is incomplete"
    changed = {path for path, row in before.items() if hashlib.sha256(content[path]).hexdigest() != row[0]}
    added = {path for path in content if path not in before and not path.startswith("/var/log/")}
    assert len(changed) > 8, "the changed file is the only one"

    # An upload that worked although its client never signed in to the website
    log = "".join(gzip.decompress(data).decode() if path.endswith(".gz") else data.decode()
                  for path, data in content.items() if path.startswith("/var/log/apache2/access.log"))
    rows = [REQUEST.fullmatch(line).groups() for line in log.splitlines()]
    signed_in = {row[0] for row in rows if row[3] == "POST" and row[4] == "/admin/login.php" and row[5] == "302"}
    uploads = [row for row in rows if row[3] == "POST" and row[4].startswith("/admin/media/upload.php")]
    suspicious = [row for row in uploads if row[5] == "302" and row[0] not in signed_in]
    assert len(suspicious) == 1 and len(uploads) > 15, "the upload is not unique"
    client, time, request = suspicious[0][:3]
    time = datetime.strptime(time, "%d/%b/%Y:%H:%M:%S %z").astimezone(timezone.utc)
    first = [path for path in added if parse(after[path][3]) == time]
    assert len(first) == 1, "the first file is ambiguous"
    assert any(row[0] == client and row[4] == first[0].split("halcyon", 1)[1] for row in rows), "the file was never used"

    untouched = [path for path in changed if before[path][2] == after[path][3]]
    assert len(untouched) == 1, "the changed file is ambiguous"

    # The account that got another key after the first file
    keys = [path for path in changed if path.endswith("authorized_keys") and parse(after[path][4]) > time]
    assert len(keys) == 1
    account = keys[0].split("/")[2]
    fingerprints = {"SHA256:" + base64.b64encode(hashlib.sha256(base64.b64decode(line.split()[1])).digest()).decode().rstrip("=")
                    for line in content[keys[0]].decode().splitlines()}
    sign_ins = [(datetime.strptime(f"{time.year} {moment} +0200", "%Y %b %d %H:%M:%S %z"), name, address, key)
                for moment, name, address, key in SIGN_IN.findall(content["/var/log/auth.log"].decode())]
    usual = {row[2] for row in sign_ins if row[1] == account and row[0] < time}
    unusual = [row for row in sign_ins if row[1] == account and row[2] not in usual]
    assert unusual[0][0] > time and {row[3] for row in unusual[1:]} < fingerprints

    # Everything that starts by itself and was changed after this sign-in
    hidden = {path for path in added | changed if path.startswith(WEB) and not path.endswith(".jpg")}
    starters = [path for path in added | changed if not path.startswith(WEB) and parse(after[path][4]) > unusual[0][0]
                and re.search(r"^(@reboot|ExecStart=)", content[path].decode(), re.MULTILINE)]
    assert len(starters) == 1 and any(path in content[starters[0]].decode() for path in hidden), "the restart is ambiguous"

    # Shortcuts must fail
    pages = [path for path in added if path.startswith(WEB) and not path.endswith(".jpg")]
    assert min(pages, key=lambda path: after[path][3]) != first[0], "the oldest new file is the first one"
    assert next(row for row in sign_ins if row[1] == account)[2] != unusual[0][2]
    assert unusual[1][2] != unusual[0][2], "the new key leads to the first address"
    assert sum(1 for path in added | changed if path.startswith("/etc/")) >= 3
    for name, file in files.items():  # nothing in the copy can do anything
        if name.endswith((".php", ".phtml")):
            assert re.fullmatch(rb"<\?php\n/\*(?:(?!\*/).)*\*/\n", file.content, re.DOTALL), f"{name} is not a comment"
    return {"file": first[0], "time": f"{time:%H:%M:%S}", "changed": untouched[0], "restart": starters[0],
            "login": f"{account}@{unusual[0][2]}", "request": request}


def check(seed):
    files, answers = create(str(seed))
    assert create(str(seed)) == (files, answers), "the evidence is not reproducible"
    assert solve(files) == answers, f"seed {seed}"
    return tuple(answers.values())


if __name__ == "__main__":
    with ProcessPoolExecutor(max_workers=min(4, os.cpu_count() or 1)) as pool:
        results = list(pool.map(check, range(100), chunksize=5))
    assert len(set(results)) == len(results), "two seeds have the same answers"
    print(f"ok, {len(results)} seeds")
