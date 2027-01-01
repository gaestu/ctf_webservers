"""Handshake - creates the certificates, checks the answers and holds the flag."""
import os
import re
from pathlib import Path

from flask import Flask, render_template, request

from evidence import DOMAIN, SERVICES, create

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024

FLAG = os.environ["FLAG"]
DATA = Path("/data")  # with the volumes evidence and tls

QUESTIONS = [
    ("expired", "Which service sends an expired certificate?", "Host name"),
    ("name", "Which service sends a certificate that is not valid for its host name?", "Host name"),
    ("chain", "Which service does not send the intermediate certificate?", "Host name"),
    ("authority", "Which service sends a certificate that was not issued under the given root certificate?", "Host name"),
    ("serial", "Compare the server certificates of all six services. What is the serial number of the one whose "
     "validity ends last?", "Hexadecimal"),
]


def prepare():
    files, answers = create(os.environ["SEED"])
    for name, text in files.items():
        # Replace in one step, so that nobody reads half a file after a restart.
        target = DATA / name
        temporary = target.with_name(f".{target.name}")
        temporary.write_text(text)
        temporary.replace(target)
    return answers


ANSWERS = prepare()


def normalize(key, value):
    value = re.sub(r"\s", "", value).casefold()
    if key == "serial":
        return re.sub(r"^(serial=)?(0x)?0*", "", value).replace(":", "")
    value = re.sub(r"^https://|(:443)?/?$", "", value).rstrip(".")
    return value.removesuffix(f".{DOMAIN}")


@app.route("/", methods=["GET", "POST"])
def report():
    given = {key: request.form.get(key, "")[:200] for key in ANSWERS}
    solved = None
    if request.method == "POST":
        solved = all(normalize(key, given[key]) == normalize(key, answer) for key, answer in ANSWERS.items())
    return render_template("report.html", questions=QUESTIONS, given=given, solved=solved,
                           services=[f"{name}.{DOMAIN}" for name in SERVICES], flag=FLAG if solved else None)


@app.get("/healthz")
def healthz():
    return "ok"
