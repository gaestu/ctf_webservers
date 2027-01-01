"""Wiretap - creates the evidence, checks the answers and holds the flag."""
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
    ("request", "One reply contains another value than the database delivered for it. Which request led to this reply?",
     "Value of its X-Request-ID header"),
    ("query", "Which packet carries the database query that fetched this value?", "Frame number in the file, from 1"),
    ("stored", "Which value did the database return to this query?", "Number, exactly as sent by the database"),
    ("shown", "Which value did the application put in its reply?", "Number, exactly as in the reply"),
    ("connection", "One established TCP connection was reset. Which side had opened it?", "IPv4 address:port"),
    ("side", "Which host sent the reset?", "IPv4 address"),
]


def prepare():
    files, answers = create(os.environ["SEED"])
    for name, data in files.items():
        # Replace in one step, so that nobody reads half a file after a restart.
        temporary = EVIDENCE / f".{name}"
        temporary.write_bytes(data)
        temporary.replace(EVIDENCE / name)
    return answers


ANSWERS = prepare()


def normalize(key, value):
    value = re.sub(r"\s", "", value).casefold()
    if key in ("stored", "shown"):
        value = value.replace("−", "-").replace(",", ".").removeprefix("+")
    return value.removeprefix("#") if key == "query" else value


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
