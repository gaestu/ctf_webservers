#!/usr/bin/env python3
"""Solves the challenge with OpenSSL from the certificates alone and compares the answers."""
import os
import re
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).parent / "report"))
from evidence import create  # noqa: E402

CERTIFICATE = re.compile(r"-----BEGIN CERTIFICATE-----.*?-----END CERTIFICATE-----\n", re.DOTALL)


def openssl(*arguments):
    result = subprocess.run(["openssl", *arguments], capture_output=True, text=True)
    return result.returncode, result.stdout + result.stderr


def only(names):
    assert len(names) == 1, f"ambiguous: {names}"
    return names[0]


def solve(folder):
    """Uses the root certificate, the names of the services and what each service sends."""
    hosts = [line.partition(":")[0] for line in (folder / "evidence/services.txt").read_text().splitlines()]
    sent = {host: CERTIFICATE.findall((folder / f"tls/{host.partition('.')[0]}.pem").read_text()) for host in hosts}
    (folder / "all.pem").write_text("".join(text for chain in sent.values() for text in chain[1:]))
    found = {host: {} for host in hosts}
    for host, chain in sent.items():
        leaf, rest = folder / "leaf.pem", folder / "rest.pem"
        leaf.write_text(chain[0])
        rest.write_text("".join(chain[1:]))

        def verify(extra, *options):
            return openssl("verify", "-CAfile", str(folder / "evidence/root-ca.pem"), "-no-CApath", "-no-CAstore",
                           *(["-untrusted", str(extra)] if extra.read_text() else []), *options, str(leaf))

        details = openssl("x509", "-in", str(leaf), "-noout", "-subject", "-dates", "-serial")[1]
        start, end = (datetime.strptime(text, "%b %d %H:%M:%S %Y")
                      for text in re.findall(r"(?:Before|After)=(.+) GMT", details))
        found[host] = {
            "expired": "certificate has expired" in verify(rest)[1],
            "renamed": "does NOT match" in openssl("x509", "-in", str(leaf), "-noout", "-checkhost", host)[1],
            "broken": verify(rest, "-no_check_time")[0] != 0,
            "foreign": verify(folder / "all.pem", "-no_check_time")[0] != 0,
            "other subject": f"CN={host}" not in details.replace(" ", ""),
            "fine": verify(rest, "-verify_hostname", host)[0] == 0,
            "end": end, "period": end - start, "serial": re.search("serial=(.+)", details)[1],
        }

    def having(key):
        return [host for host in hosts if found[host][key]]

    foreign = only(having("foreign"))
    answers = {
        "expired": only(having("expired")),
        "name": only(having("renamed")),
        "chain": only([host for host in having("broken") if host != foreign]),
        "authority": foreign,
        "serial": found[max(hosts, key=lambda host: found[host]["end"])]["serial"],
    }
    # Obvious but wrong: look only at the subject, at the first error, or at the length of the period
    assert len(having("other subject")) == 3 and len(having("broken")) == 2
    assert len(sent[answers["chain"]]) == 1 and len(having("fine")) == 2
    assert found[max(hosts, key=lambda host: found[host]["period"])]["serial"] != answers["serial"]
    remaining = sorted(details["end"] for details in found.values())
    assert remaining[1] > datetime.now() + timedelta(days=365) and remaining[-1] - remaining[-2] > timedelta(days=30)
    return answers


def check(seed):
    now = datetime.now(timezone.utc)
    files, answers = create(str(seed), now)
    assert create(str(seed), now) == (files, answers), "the certificates are not reproducible"
    assert create(str(seed), now + timedelta(days=99))[1] == answers, "the answers depend on the date"
    with TemporaryDirectory() as name:
        folder = Path(name)
        for path, text in files.items():
            (folder / path).parent.mkdir(exist_ok=True)
            (folder / path).write_text(text)
        assert solve(folder) == answers, f"seed {seed}"
    return tuple(answers.values())


if __name__ == "__main__":
    with ProcessPoolExecutor(max_workers=min(4, os.cpu_count() or 1)) as pool:
        results = list(pool.map(check, range(100), chunksize=5))
    assert len(set(results)) == len(results), "two seeds have the same answers"
    print(f"ok, {len(results)} seeds")
