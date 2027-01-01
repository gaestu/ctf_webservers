"""Torn Pages - plans the evidence, checks the answers and holds the flag."""
import json
import os
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path

from flask import Flask, render_template, request

from evidence import create, subject

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024

FLAG = os.environ["FLAG"]
PLAN = Path("/plan")

QUESTIONS = [
    ("table", "Which table did the file {file} belong to when the server stopped?", "Name of the table"),
    ("shelf", "The row with the id {holding} in the table holdings was changed several times. Which value did its column "
              "shelf have directly before the last committed change of this row?", "Exactly as stored"),
    ("amount", "A transaction that was rolled back had changed the row with the id {payment} in the table payments. "
               "Which amount did it write?", "Amount, like 1234.50"),
    ("digest", "What is the SHA-256 of the column body of the row with the id {document} in the table documents? "
               "Use the text that was visible when the server stopped, in UTF-8 and without any addition.",
     "64 hexadecimal digits"),
    ("rows", "How many rows of the table loans were visible to a new transaction when the server stopped?", "Number"),
    ("fees", "What is the sum of the column fee over these visible rows, as the server would have calculated it?",
     "Amount, like 1234.50"),
]


def prepare():
    seed = os.environ["SEED"]
    files, answers = create(seed)
    for name, text in files.items():
        if (PLAN / name).exists() and (PLAN / name).read_text() != text:
            # The files of another plan do not fit. "archive" creates new ones when it starts again.
            (PLAN / "result.json").unlink(missing_ok=True)
        # Replace in one step, so that nobody reads half a file after a restart.
        temporary = PLAN / f".{name}"
        temporary.write_text(text)
        temporary.replace(PLAN / name)
    return answers, subject(seed)


ANSWERS, SUBJECT = prepare()


def normalize(key, value):
    value = "".join(value.casefold().split())
    if key == "rows":
        return re.sub(r"[.,'’]", "", value)
    if key not in ("amount", "fees"):
        return value
    value = re.sub(r"['’]", "", value)
    if "." not in value:
        value = re.sub(r",(\d\d)$", r".\1", value)
    try:
        return Decimal(value.replace(",", ""))
    except InvalidOperation:
        return None


@app.route("/", methods=["GET", "POST"])
def report():
    try:
        # The number of the file is only known after "archive" has created it.
        details = {**SUBJECT, **json.loads((PLAN / "result.json").read_text())}
    except FileNotFoundError:
        return "The evidence is not ready yet.", 503
    given = {key: request.form.get(key, "")[:200] for key in ANSWERS}
    solved = None
    if request.method == "POST":
        solved = all(normalize(key, given[key]) == normalize(key, answer) for key, answer in ANSWERS.items())
    questions = [(key, text.format(**details), example) for key, text, example in QUESTIONS]
    return render_template("report.html", questions=questions, given=given, solved=solved,
                           flag=FLAG if solved else None)


@app.get("/healthz")
def healthz():
    return "ok"
