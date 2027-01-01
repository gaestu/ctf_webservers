"""Night Shift - creates the evidence, checks the answers and holds the flag."""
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
    ("client", "Which client address scanned the site?", "IPv4 address"),
    ("names", "How many different user names that do not exist did this client try?", "Number"),
    ("time", "When did this client receive its first reply with status 200 from a page below /admin/?",
     "HH:MM:SS in UTC"),
    ("agent", "Which user agent did it send after the scan?", "Exactly as in the log"),
    ("bytes", "How many bytes did the server send to this client in total, according to the access log?", "Number"),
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
    return re.sub(r"[\s.,'’]", "", value) if key in ("names", "bytes") else value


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
