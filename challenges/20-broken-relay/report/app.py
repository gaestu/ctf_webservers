"""Broken Relay - creates the evidence, checks the answers and holds the flag."""
import os
from pathlib import Path

from flask import Flask, render_template, request

from evidence import create

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024

FLAG = os.environ["FLAG"]
EVIDENCE = Path("/evidence")

QUESTIONS = [
    ("body", "Which directive caused the errors with status 413?", "Complete directive with its value"),
    ("socket", "Which socket path in the configuration is wrong and caused the errors with status 502?",
     "Absolute path"),
    ("limit", "Which limit did the requests with status 503 exceed?",
     "Name of the zone, or of the setting if it has no zone"),
    ("script", "Which PHP script ran longer than nginx waits for it, so that visitors saw status 504?",
     "File name, such as index.php"),
    ("directory", "Which directory has the permissions that caused the errors with status 403?",
     "Absolute path"),
]


def prepare():
    files, answers = create(os.environ["SEED"])
    for name, text in files.items():
        # Replace in one step, so that nobody reads half a file after a restart.
        target = EVIDENCE / name
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(f".{target.name}")
        temporary.write_text(text)
        temporary.replace(target)
    return answers


ANSWERS = prepare()


def normalize(key, value):
    value = value.strip().casefold()
    if key == "body":
        return " ".join(value.rstrip("; ").split())
    if key == "socket":
        return value.removeprefix("unix:")
    return value.rstrip("/") if key == "directory" else value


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
