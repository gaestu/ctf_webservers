"""Paper Trail - creates the evidence, checks the answers and holds the flag."""
import os
import re
from pathlib import Path

from flask import Flask, render_template, request

from evidence import create, subject

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024

FLAG = os.environ["FLAG"]
EVIDENCE = Path("/evidence")

QUESTIONS = [
    ("previous", "The owner of the painting {number} was changed twice within a few seconds. "
                 "Who was the owner before these changes?", "Name, as in the database"),
    ("interim", "Who was the owner for a few seconds in between?", "Name, as in the database"),
    ("time", "When was the row changed to the present owner? Give the time of the change of this row, "
             "not of the commit.", "YYYY-MM-DD HH:MM:SS in UTC"),
    ("others", "Which other paintings did the same transaction change in the table artworks?",
     "Inventory numbers, separated by commas"),
    ("editor", "Which member of staff does the row name as its editor after this change?", "Name, as in the database"),
]


def prepare():
    seed = os.environ["SEED"]
    files, answers = create(seed)
    for name, data in files.items():
        # Replace in one step, so that nobody reads half a file after a restart.
        temporary = EVIDENCE / f".{name}"
        temporary.write_bytes(data)
        temporary.replace(EVIDENCE / name)
    return answers, [(key, text.format(**subject(seed)), example) for key, text, example in QUESTIONS]


ANSWERS, QUESTIONS = prepare()


def normalize(key, value):
    value = " ".join(value.casefold().split())
    if key == "others":
        return sorted(set(re.split(r"[\s,;]+", value.strip(" ,;"))))
    if key == "time":
        return re.sub(r"(?<=\d)t(?=\d)", " ", value).removesuffix("z").removesuffix("utc").strip()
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
