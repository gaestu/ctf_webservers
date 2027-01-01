"""Three Cellars - creates the data of the databases, checks the answers and holds the flag."""
import os
import re
from pathlib import Path

from flask import Flask, render_template, request

from evidence import create

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024

FLAG = os.environ["FLAG"]
STOCK = Path("/stock")

QUESTIONS = [
    ("bottle", "Which wine is in stock in all three cellars? At least one bottle of the same vintage has to be there.",
     "Winery, wine and vintage, e.g. Chateau Muster Cuvee Nobody 1999"),
    ("schema", "Which schema of the merchant in PostgreSQL is not on the search path of your account?", "Name"),
    ("goods", "All rows of the table in this schema list the same goods. Which goods?", "As in the table"),
    ("table", "Your account sees all tables of the MariaDB database, but may not read a single column of one of them. "
              "Which table is it?", "Name"),
    ("key", "Which Redis key expires?", "Complete name of the key"),
    ("type", "Which data type does this key have?", "Name of the type in Redis"),
]


def prepare():
    files, answers = create(os.environ["SEED"])
    for name, text in files.items():
        # Replace in one step, so that no database reads half a file after a restart.
        temporary = STOCK / f".{name}"
        temporary.write_text(text)
        temporary.replace(STOCK / name)
    return answers


ANSWERS = prepare()


def normalize(key, value):
    value = value.strip().strip("'\"`").casefold()
    if key in ("bottle", "goods", "type"):
        value = re.sub(r"[\W_]+", " ", value).strip()
    return "zset" if value == "sorted set" else value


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
