"""Rosewater Bakery - intentionally vulnerable training application."""
import base64
import binascii
import json
import os
from pathlib import Path

from flask import (Flask, Response, abort, redirect, render_template, request,
                   send_from_directory, url_for)

app = Flask(__name__)

FLAG = os.environ["FLAG"]
ARCHIVE = Path(__file__).parent / "archive"
COOKIE = "crumbs_session"
STAFF = {"mira": "sourdough-since-1987"}


def encode_session(data):
    return base64.urlsafe_b64encode(json.dumps(data).encode()).decode()


def read_session():
    try:
        data = json.loads(base64.urlsafe_b64decode(request.cookies.get(COOKIE, "")))
    except (binascii.Error, ValueError):
        return None
    return data if isinstance(data, dict) and "user" in data else None


@app.get("/")
def home():
    return render_template("home.html")


@app.get("/robots.txt")
def robots():
    return Response("User-agent: *\nDisallow: /archive/\nDisallow: /staff\n", mimetype="text/plain")


@app.get("/archive/")
def archive():
    files = sorted((f.name, f.stat().st_size) for f in ARCHIVE.iterdir())
    return render_template("archive.html", files=files)


@app.get("/archive/<name>")
def archive_file(name):
    return send_from_directory(ARCHIVE, name, mimetype="text/plain")


@app.route("/staff", methods=["GET", "POST"])
def staff():
    if request.method == "GET":
        return redirect(url_for("board")) if read_session() else render_template("login.html")
    user = request.form.get("user", "")
    if STAFF.get(user) != request.form.get("password"):
        return render_template("login.html", error="Wrong user name or password."), 401
    response = redirect(url_for("board"))
    response.set_cookie(COOKIE, encode_session({"user": user, "role": "staff"}), samesite="Lax")
    return response


@app.get("/staff/board")
def board():
    session = read_session()
    if session is None:
        return redirect(url_for("staff"))
    if session.get("role") not in ("staff", "manager"):
        abort(403)
    flag = FLAG if session["role"] == "manager" else None
    return render_template("board.html", session=session, flag=flag)


@app.get("/staff/logout")
def logout():
    response = redirect(url_for("home"))
    response.delete_cookie(COOKIE)
    return response


@app.get("/healthz")
def healthz():
    return "ok"
