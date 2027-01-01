"""Rotating Doors - creates the evidence, checks the answers and holds the flag."""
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
    ("order", "In which order did the customer visit the four servers? His first request on each server counts.",
     "Four server names, such as first, second, third, fourth"),
    ("duration", "How much time passed between his first and his last request, across all four servers?", "HH:MM:SS"),
    ("gap_start", "The logs of one server are missing for some time. When was its last request before the gap?",
     "YYYY-MM-DD HH:MM:SS in UTC"),
    ("gap_end", "When was the first request of the same server after the gap?", "YYYY-MM-DD HH:MM:SS in UTC"),
    ("changing", "Which server wrote local time to its log while its clock changed to summer time?", "Server name"),
]


def prepare():
    files, answers = create(os.environ["SEED"])
    for name, content in files.items():
        # Replace in one step, so that nobody reads half a file after a restart.
        target = EVIDENCE / name
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(f".{target.name}")
        temporary.write_bytes(content if isinstance(content, bytes) else content.encode())
        temporary.replace(target)
    return answers


ANSWERS = prepare()


def normalize(key, value):
    value = value.strip().casefold()
    if key == "order":
        return re.findall(r"\w+", value)
    if key in ("gap_start", "gap_end"):
        return re.sub(r"(?<=\d)[t\s]+(?=\d)", " ", re.sub(r"\s*(utc|z)$", "", value))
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
