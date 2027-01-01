"""Collects the state of one installation and prints it as JSON.

The panel sends this file to "python3 -" on this computer or, over SSH, on a
server. Arguments: FOLDER status | FOLDER secrets CHALLENGE... | FOLDER log
"""
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
LOG = Path("/var/log/ctf-setup.log")


def run(*command):
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as error:
        return 1, "", str(error)
    return result.returncode, result.stdout, result.stderr


def setup():
    """State of deploy/vultr-setup.sh: done, running or failed."""
    if ROOT != Path("/opt/ctf"):
        return "done"
    if LOG.exists() and " done. Manage" in LOG.read_text(errors="replace"):
        return "done"
    return "running" if "running" in run("cloud-init", "status")[1] else "failed"


def status():
    result = {"setup": setup(), "challenges": [], "error": ""}
    if not (ROOT / "ctf.sh").exists():
        return result
    code, output, error = run(str(ROOT / "ctf.sh"), "status")
    if code:
        result["error"] = error.strip()[-500:]
        return result
    readme = (ROOT / "README.md").read_text()
    topics = dict(re.findall(r"^\| \[(\d\d-[a-z0-9-]+)\]\([^)]*\) \| \w+ \| ([^|]+) \|", readme, re.MULTILINE))
    issues = re.findall(r"\*\*Known issue:\*\* (\d\d-[a-z0-9-]+)", readme)
    for line in output.splitlines()[1:]:
        name, level, state, url = line.split()
        briefing = ROOT / "challenges" / name / "BRIEFING.md"
        result["challenges"].append({"id": name, "level": level, "running": state == "running", "url": url,
                                     "topics": topics.get(name, ""), "issue": name in issues,
                                     "briefing": briefing.read_text() if briefing.exists() else ""})
    return result


def secrets(names):
    known = {item["id"]: item for item in status()["challenges"]}
    result = []
    for name in names:
        if name not in known:
            continue
        folder, values = ROOT / "challenges" / name, {}
        if (folder / ".env").exists():
            for line in (folder / ".env").read_text().splitlines():
                key, separator, value = line.partition("=")
                if separator and not key.startswith("#"):
                    values[key] = value
        result.append({"id": name, "url": known[name]["url"], "password": values.get("TERMINAL_PASSWORD", ""),
                       "flags": {key: value for key, value in values.items() if key.startswith("FLAG")},
                       "briefing": known[name]["briefing"]})
    return result


if __name__ == "__main__":
    mode = sys.argv[2]
    if mode == "status":
        print(json.dumps(status()))
    elif mode == "secrets":
        print(json.dumps(secrets(sys.argv[3:])))
    elif mode == "log":
        print(json.dumps(LOG.read_text(errors="replace")[-20000:] if LOG.exists() else "No log yet."))
