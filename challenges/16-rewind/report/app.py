"""Rewind - creates the evidence, checks the answers and holds the flag."""
import os
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path

from flask import Flask, render_template, request

from evidence import create, subject

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024

FLAG = os.environ["FLAG"]
VOLUMES = Path("/")
MONEY = ("balance", "undone", "difference")

QUESTIONS = [
    ("balance", "What was the committed balance of account {account} on {date} at {time} UTC?", "Amount, like 1234.50"),
    ("undone", "One change to the balance of account {account} ran without an error on that day, but never took effect. "
               "By how much would it have changed the balance?", "Amount, negative for a debit, like -12.50"),
    ("session", "One committed change of a balance in the log has no entry in the journal of the database. "
                "Which server process made it?", "Process ID"),
    ("account", "One account in the database does not have the balance that follows from the backup and the whole log. "
                "Which one?", "Account number"),
    ("difference", "By how much is the balance of this account in the database higher or lower than it should be?",
     "Amount, negative if it is too low, like -12.50"),
]


def prepare():
    seed = os.environ["SEED"]
    files, answers = create(seed)
    for name, text in files.items():
        # Replace in one step, so that nobody reads half a file after a restart.
        target = VOLUMES / name
        temporary = target.with_name(f".{target.name}")
        temporary.write_text(text)
        temporary.replace(target)
    return answers, [(key, text.format(**subject(seed)), example) for key, text, example in QUESTIONS]


ANSWERS, QUESTIONS = prepare()


def normalize(key, value):
    value = re.sub(r"[\s'’]", "", value).replace("−", "-")
    if key not in MONEY:
        return value
    if "." not in value:
        value = re.sub(r",(\d\d)$", r".\1", value)
    try:
        return Decimal(value.replace(",", ""))
    except InvalidOperation:
        return None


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
