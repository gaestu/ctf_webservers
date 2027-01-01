"""Coffee Machine - creates the evidence, checks the answers and holds the flag."""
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
    ("application", "Which application does the server currently deliver from a folder outside webapps?",
     "Context path, such as /example"),
    ("port", "On which port does the connector behind the reverse proxy currently listen?", "Number"),
    ("user", "Which user may currently use the text interface of the manager application?", "User name"),
    ("failed", "Which application was affected by the last failed deployment?", "Context path, such as /example"),
    ("cause", "Which exception was the root cause of the last failed deployment?",
     "Full class name, such as java.io.EOFException"),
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
    return value.strip("/") if key in ("application", "failed") else value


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
