"""Specimen Drawer - creates the documents, checks the answers and holds the flag."""
import os
import re
from pathlib import Path

from flask import Flask, render_template, request

from evidence import create, subject

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024

FLAG = os.environ["FLAG"]
COLLECTION = Path("/collection")

PERSON, YEAR = subject(os.environ["SEED"])

QUESTIONS = [
    ("count", f"How many beetles (Coleoptera) did {PERSON} collect in {YEAR}, alone or together with others? Every way "
              "of writing the name and the year counts, and every document in specimens is one animal.", "Number"),
    ("field", "Which field exists in only one document of the collection specimens? Nested fields count as well.",
     "Name of the field, without the path"),
    ("drawer", "Which drawer holds the most different species?", "As in _id, e.g. Z-99"),
    ("document", "Exactly one document in the database refers to a specimen that does not exist. What is its _id?",
     "As in the document, e.g. X-999"),
]


def prepare():
    files, answers = create(os.environ["SEED"])
    for name, text in files.items():
        # Replace in one step, so that no database reads half a file after a restart.
        temporary = COLLECTION / f".{name}"
        temporary.write_text(text)
        temporary.replace(COLLECTION / name)
    return answers


ANSWERS = prepare()


def normalize(key, value):
    value = value.strip().strip("'\"`").casefold()
    if key == "count":
        return re.sub(r"[\s.,'’]", "", value)
    return value.rpartition(".")[2] if key == "field" else value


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
