"""Stale Bread - creates the evidence, checks the answers and holds the flag."""
import os
import re
from pathlib import Path

from flask import Flask, render_template, request

from evidence import create

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024

FLAG = os.environ["FLAG"]
EVIDENCE = Path("/evidence")

QUESTIONS = [
    ("path", "Which path does the cache keep longer than the origin allows?", "Path, for example /contact"),
    ("parameter", "Which query parameter changes the page, but is missing from the cache key?",
     "Name of the parameter"),
    ("customers", "Which two customers therefore got the same page, although they had asked for different ones?",
     "Two IPv4 addresses, separated by a comma"),
    ("seconds", "The office uploaded a new price list for the path from question 1. How many seconds after the upload "
     "did the cache send the old price list for the last time?", "Number"),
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
    if key == "path":
        return value.strip("/")
    if key == "parameter":
        return re.sub(r"^(\$arg_|[?&])|=$", "", value)
    if key == "customers":
        return sorted(address for address in re.split(r"[\s,;]+|\band\b", value) if address)
    return re.sub(r"[\s.,'’]", "", value)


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
