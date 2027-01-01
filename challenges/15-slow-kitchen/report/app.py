"""Slow Kitchen - creates the evidence and the data, checks the answers and holds the flag."""
import os
import re
from pathlib import Path

from flask import Flask, render_template, request

from evidence import create

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024

FLAG = os.environ["FLAG"]
VOLUMES = Path("/volumes")

QUESTIONS = [
    ("entries", "Queries that differ only in their values are of the same kind. Which kind used the most time in total? "
                "Give the number of its entries in the log.", "Number"),
    ("table", "Which table does the server read completely for every query of this kind?", "Name"),
    ("index", "The kind with the second highest total time searches a column that has an index. Which existing index "
              "can the server not use for it?", "Name of the index"),
    ("function", "Which function in this second query prevents that?", "Name of the function"),
    ("time", "The load began with the first query of the kind from question 1. When did this query start? The time when "
             "it was logged does not count.", "HH:MM:SS in UTC"),
]


def prepare():
    files, answers = create(os.environ["SEED"])
    for name, text in files.items():
        # Replace in one step, so that nobody reads half a file after a restart.
        path = VOLUMES / name
        temporary = path.with_name(f".{path.name}")
        temporary.write_text(text)
        temporary.replace(path)
    return answers


ANSWERS = prepare()


def normalize(key, value):
    value = value.strip().strip("'\"`").casefold()
    if key == "entries":
        return re.sub(r"[\s.,'’]", "", value)
    return value.partition("(")[0].strip() if key == "function" else value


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
