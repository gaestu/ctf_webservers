"""Crossroads - creates the evidence, checks the answers and holds the flag."""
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
    ("server", "Which application server causes the failed orders?", "Name of the server"),
    ("state", "Who ended these failed connections, and in which phase? Give the two characters that HAProxy logs for this.",
     "Two characters, upper and lower case as in the log"),
    ("setting", "Which changed setting of the health check hides the problem since the change?",
     "Keyword and value from the new configuration, such as: weight 10"),
    ("queue", "What is the longest time that a request waited in the queue and was then still passed on to a server?",
     "Milliseconds"),
    ("orders", "How many orders (POST /order) ended on this server with the two characters from question 2, in both logs "
     "together?", "Number"),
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
    value = value.strip()
    if key == "state":
        return value  # s and S have different meanings
    if key in ("queue", "orders"):
        return re.sub(r"[\s.,'’]|ms$", "", value)
    return " ".join(re.split(r"[\s=:]+", value)).casefold()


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
