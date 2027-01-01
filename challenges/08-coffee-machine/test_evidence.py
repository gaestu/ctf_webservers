#!/usr/bin/env python3
"""Solves the challenge from the files of the server alone and compares the answers."""
import os
import re
import sys
import xml.etree.ElementTree as ElementTree
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "report"))
from evidence import create  # noqa: E402

NAMESPACE = "{http://tomcat.apache.org/xml}"
DEPLOYED = re.compile(r"Deployment of deployment descriptor \[(\S+)\] has finished")
FAILED = re.compile(r"^(\S+ \S+) SEVERE .*(?:Context \[(\S+)\] startup failed|"
                    r"Error deploying deployment descriptor \[\S+/(\S+)\.xml\])", re.M)


def entries(text):
    """Splits a log into entries, so that a stack trace stays with its first line."""
    return re.split(r"(?m)^(?=\d\d-\w{3}-\d{4} )", text)[1:]


def solve(files):
    log = files["logs/catalina.out"]
    last_start = log[log.rindex("Server version name:"):]

    external = []
    for name, text in files.items():
        if re.fullmatch(r"conf/Catalina/localhost/[^/]+\.xml", name):
            folder = ElementTree.fromstring(text.encode()).get("docBase")
            failed = f"Error deploying deployment descriptor [/srv/tomcat/{name}]" in last_start
            assert f"/srv/tomcat/{name}" in DEPLOYED.findall(last_start)
            if folder and not failed:
                external.append("/" + name.rpartition("/")[2].removesuffix(".xml").replace("#", "/"))
    assert len(external) == 1, "more than one application is outside webapps"

    connectors = ElementTree.fromstring(files["conf/server.xml"].encode()).iter("Connector")
    proxied = [connector.get("port") for connector in connectors if connector.get("proxyName")]
    assert len(proxied) == 1, "more than one connector is behind a proxy"
    # Tomcat copies catalina.properties to the system properties, which replaces the option in setenv.sh.
    port = re.search(rf"^{re.escape(proxied[0].strip('${}'))}=(\d+)$", files["conf/catalina.properties"], re.M)[1]
    assert f'Starting ProtocolHandler ["http-nio-{port}"]' in last_start
    option = re.search(r"-Dhttp\.proxied\.port=(\d+)", files["bin/setenv.sh"])[1]
    assert f'"http-nio-{option}"' not in log, "the option in setenv.sh has an effect"

    users = ElementTree.fromstring(files["conf/tomcat-users.xml"].encode())
    roles = {group.get("groupname"): group.get("roles").split(",") for group in users.iter(f"{NAMESPACE}group")}
    allowed = []
    for user in users.iter(f"{NAMESPACE}user"):
        own = (user.get("roles") or "").split(",")
        for group in (user.get("groups") or "").split(","):
            own += roles.get(group, [])
        if "manager-script" in own:
            allowed.append(user.get("username"))
    assert len(allowed) == 1, "more than one user has the role"

    time, context, descriptor = FAILED.findall(log)[-1]
    assert context and not descriptor
    package = context.strip("/")
    local = [entry for name in files if re.match(r"logs/localhost\.", name) for entry in entries(files[name])]
    matching = [entry for entry in local if entry.startswith(time) and f"[example.kesselhaus.{package}." in entry]
    assert len(matching) == 1, "the stack trace is ambiguous"
    causes = re.findall(r"Caused by: ([\w.$]+)", matching[0])
    assert len(causes) >= 3 and len(set(causes)) == len(causes)

    last = local[-1]
    assert "Servlet.service()" in last and re.findall(r"Caused by: ([\w.$]+)", last)[-1] != causes[-1], \
        "the last exception in the log is also the right answer"
    return {"application": external[0], "port": port, "user": allowed[0], "failed": context, "cause": causes[-1]}


def check(seed):
    files, answers = create(str(seed))
    assert create(str(seed)) == (files, answers), "the evidence is not reproducible"
    assert solve({name.removeprefix("tomcat/"): text for name, text in files.items()}) == answers, f"seed {seed}"
    return tuple(answers.values())


if __name__ == "__main__":
    with ProcessPoolExecutor(max_workers=min(4, os.cpu_count() or 1)) as pool:
        results = list(pool.map(check, range(200), chunksize=10))
    assert len(set(results)) == len(results), "two seeds have the same answers"
    print(f"ok, {len(results)} seeds")
