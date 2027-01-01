"""Quiet Process - creates the jobs and the plan for the processes, checks the answers and holds the flag."""
import os
from pathlib import Path

from flask import Flask, render_template, request

from evidence import create

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024

FLAG = os.environ["FLAG"]
EVIDENCE = Path("/evidence")
HANDOVER = Path("/handover")  # only readable for the supervisor in the shell container

PROGRAM = "File name of its program, without the path"
QUESTIONS = [
    ("holder", "Which process keeps the large deleted file open?", PROGRAM),
    ("line", "What does the first line of this deleted file say?", "The complete line"),
    ("program", "Which process shows the name of a different program?", PROGRAM),
    ("port", "On which local TCP port does this second process accept connections?", "Number"),
    ("job", "Which job started this second process?", "Name of a file in /srv/news/jobs"),
]


def write(target, text, mode):
    """Replaces a file in one step, so that nobody reads half a file after a restart."""
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(f".{target.name}.new")
    temporary.unlink(missing_ok=True)
    temporary.touch(mode=0o600)
    temporary.write_text(text)
    temporary.chmod(mode)
    temporary.replace(target)


def prepare():
    files, answers = create(os.environ["SEED"])
    write(HANDOVER / "plan.json", files.pop("plan.json"), 0o640)
    for name, text in files.items():
        write(EVIDENCE / name, text, 0o644)
    return answers


ANSWERS = prepare()


def normalize(key, value):
    value = " ".join(value.split()).casefold()
    return value.rpartition("/")[2] if key in ("holder", "program", "job") else value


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
