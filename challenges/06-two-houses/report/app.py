"""Two Houses - creates the evidence, checks the answers and holds the flag."""
import os
import re
from pathlib import Path

from flask import Flask, render_template, request

from evidence import Link, build

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024

FLAG = os.environ["FLAG"]
EVIDENCE = Path("/evidence")
PACKAGES = Path("packages")  # unchanged files from the Debian packages


def put(path, content):
    """Writes a file or link in one step, so that nobody reads half a file after a restart."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.new")
    temporary.unlink(missing_ok=True)
    if isinstance(content, Link):
        temporary.symlink_to(content)
    else:
        temporary.write_bytes(content if isinstance(content, bytes) else content.encode())
    temporary.replace(path)


def prepare():
    files, answers, url = build(os.environ["SEED"])
    packaged = {f"config/{path.relative_to(PACKAGES)}": path.read_bytes()
                for path in PACKAGES.rglob("*") if path.is_file()}
    for name, content in (packaged | files).items():
        put(EVIDENCE / name, content)
    return answers, url


ANSWERS, URL = prepare()

QUESTIONS = [
    ("unknown", "nginx receives a request on port 80 with a host name that it does not know. Which site answers?",
     "Host name as in server_name"),
    ("directory", f"From which directory does nginx read the file for {URL} ?", "Absolute path of the directory"),
    ("old", "All sites were moved from /var/www to /srv/www. Which active virtual host in Apache still has its "
            "document root in the old place?", "Host name as in ServerName"),
    ("module", "Which module is not loaded in Apache, so that a rule in an active virtual host has no effect?",
     "Name as in LoadModule, such as alias_module"),
]


def normalize(key, value):
    value = value.strip().casefold()
    if key == "directory":
        return value.rstrip("/")
    if key == "module":  # mod_alias, mod_alias.c and alias_module are the same
        return re.sub(r"^mod_|(_module|\.c|\.so|\.load)$", "", value)
    return value


@app.route("/", methods=["GET", "POST"])
def report():
    given = {key: request.form.get(key, "")[:200] for key in ANSWERS}
    solved = None
    if request.method == "POST":
        solved = all(normalize(key, given[key]) == normalize(key, answer) for key, answer in ANSWERS.items())
    return render_template("report.html", questions=QUESTIONS, given=given, solved=solved,
                           flag=FLAG if solved else None)


@app.get("/healthz")
def healthz():
    return "ok"
