"""Wrong Door - creates the evidence, checks the answers and holds the flag."""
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
    ("address", "The shop blocked a client because of one order. From which address did the outer proxy receive "
                "this order?", "IPv4 address"),
    ("headers", "How many requests in the log of the inner proxy carried X-Forwarded-For addresses that the client "
                "had sent itself?", "Number"),
    ("setting", "Which directive makes the inner proxy trust addresses that do not belong to the proxies of the "
                "pharmacy?", "Complete directive with its value"),
    ("orders", "How many accepted orders that came through the outer proxy did the shop assign to the wrong client "
               "address?", "Number"),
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
    if key == "setting":
        return " ".join(value.rstrip("; ").split())
    return re.sub(r"[\s.,'’]", "", value) if key in ("headers", "orders") else value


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
