"""Chain of Custody - creates the evidence, checks the answers and holds the flag."""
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
    ("request", "Which request ID belongs to the disputed bid?", "32 hex digits"),
    ("account", "Which account was signed in when this request was sent?", "Account name, as in the log"),
    ("client", "From which client address did this request come?", "IPv4 address"),
    ("process", "Which database process wrote the bid?", "Process ID"),
    ("record", "Which other record did the same transaction change or delete?",
     "Table and number, such as invoices:17"),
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
    return "".join(value.split()) if key == "record" else value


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
