"""Morning After - creates the evidence, checks the answers and holds the flag."""
import os
from pathlib import Path

from flask import Flask, render_template, request

from evidence import create

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024

FLAG = os.environ["FLAG"]
EVIDENCE = Path("/evidence")

PATH = "Full path on the server, starting with /"
QUESTIONS = [
    ("file", "Which file did the intruder place on the server first?", PATH),
    ("time", "At what time was this file placed?", "HH:MM:SS in UTC"),
    ("changed", "Which file of the website did the intruder change and then give its old modification time again?", PATH),
    ("restart", "Which file starts a program of the intruder after a restart of the server?", PATH),
    ("login", "With which account did the intruder sign in over SSH, and from which address the first time?",
     "account@IPv4 address"),
    ("request", "Which request in the access log placed the first file?", "Exactly as logged between the quotation marks"),
]


def prepare():
    files, answers = create(os.environ["SEED"])
    for name, file in files.items():
        target = EVIDENCE / name
        target.parent.mkdir(parents=True, exist_ok=True)
        # Replace in one step, so that nobody reads half a file after a restart.
        temporary = target.with_name(f".{target.name}.new")
        temporary.unlink(missing_ok=True)
        if file.link:
            temporary.symlink_to(file.link)
        else:
            temporary.write_bytes(file.content)
        os.utime(temporary, (file.modified, file.modified), follow_symlinks=False)
        temporary.replace(target)
    return answers


ANSWERS = prepare()


def normalize(key, value):
    value = " ".join(value.split()).casefold()
    if key in ("file", "changed", "restart"):
        value = value.removeprefix("/srv/evidence/server")
        # An enabled service is a link to its unit file.
        return value.replace("/multi-user.target.wants/", "/")
    return value.strip('"').removesuffix(" http/1.1") if key == "request" else value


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
