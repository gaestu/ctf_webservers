"""__TITLE__ - training application."""
import os

from flask import Flask, render_template

app = Flask(__name__)

FLAG = os.environ["FLAG"]  # TODO: place the flag where the briefing says it is


@app.get("/")
def home():
    return render_template("home.html")


@app.get("/healthz")
def healthz():
    return "ok"
