"""Dead Reckoning - creates the evidence, checks the answers and holds the flag."""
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
    ("container", "Which container was released twice?", "Container number"),
    ("origin", "At which service did the second release begin?", "Name of the service"),
    ("time", "When did the second release first reach the database, by the reference clock?",
     "HH:MM:SS in UTC, rounded to the nearest ten seconds"),
    ("clock", "Two clocks jumped once. Which service's clock jumped first?", "Name of the service"),
    ("jump", "By how many seconds did this clock jump?",
     "Number rounded to the nearest ten, with a minus sign if it was set back"),
    ("order", "In which order did the seven services first receive the second release?",
     "Seven names, separated by commas"),
]


def prepare():
    files, answers = create(os.environ["SEED"])
    for name, text in files.items():
        # Replace in one step, so that nobody reads half a file after a restart.
        temporary = EVIDENCE / f".{name}"
        temporary.write_text(text)
        temporary.replace(EVIDENCE / name)
    return answers


ANSWERS = prepare()


def normalize(key, value):
    value = value.strip().casefold()
    if key == "jump":
        return re.sub(r"\s|s(ec(onds)?)?$", "", value.replace("−", "-")).removeprefix("+")
    if key == "order":
        return ",".join(re.findall(r"[a-z]+", value))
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
