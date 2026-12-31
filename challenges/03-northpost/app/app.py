"""Northpost customer portal - intentionally vulnerable training application."""
import os
import sqlite3
import time
from functools import wraps
from pathlib import Path

import jwt
import requests
from flask import Flask, Response, abort, g, redirect, render_template, request, url_for
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 64 * 1024

JWT_SECRET = os.environ["JWT_SECRET"]
COOKIE = "northpost_token"
DATABASE = "/tmp/northpost.db"
LABEL_DIR = "/tmp/labels"

STAFF_PARCELS = [
    (1994, "j.holm", "Depot West", "Spare scanner batteries", "Leave with reception."),
    (1995, "a.lindqvist", "Depot North", "Uniform jackets, size M", "Signature required."),
    (1996, "t.okafor", "Finance", "Printed statements",
     "Finance no longer prints these: account data is now served by http://ledger:9000 (office network only)."),
    (1997, "j.holm", "Depot West", "Label rolls", "Second attempt, dock was closed."),
    (1998, "s.varga", "IT", "Replacement disk",
     "For the admin console. Partners' webhooks can be tested there, accounts need the role 'admin'."),
    (1999, "a.lindqvist", "Depot North", "Coffee, 12 kg", "Urgent."),
]


def connect():
    conn = sqlite3.connect(DATABASE, timeout=5)
    conn.row_factory = sqlite3.Row
    return conn


def write_label(parcel_id, recipient, destination, contents):
    Path(LABEL_DIR, f"NP-{parcel_id}.txt").write_text(
        f"NORTHPOST  NP-{parcel_id}\nTo:       {recipient}\nVia:      {destination}\nContents: {contents}\n")


def init_storage():
    Path(LABEL_DIR).mkdir(exist_ok=True)
    Path(DATABASE).unlink(missing_ok=True)
    with connect() as conn:
        conn.executescript("""
            CREATE TABLE users (name TEXT PRIMARY KEY, password TEXT NOT NULL);
            CREATE TABLE parcels (id INTEGER PRIMARY KEY, recipient TEXT, destination TEXT,
                                  contents TEXT, note TEXT);
        """)
        conn.executemany("INSERT INTO parcels VALUES (?, ?, ?, ?, ?)", STAFF_PARCELS)
    for parcel_id, recipient, destination, contents, _ in STAFF_PARCELS:
        write_label(parcel_id, recipient, destination, contents)


init_storage()


def issue_token(name):
    claims = {"sub": name, "role": "customer", "exp": int(time.time()) + 8 * 3600}
    response = redirect(url_for("parcels"))
    response.set_cookie(COOKIE, jwt.encode(claims, JWT_SECRET, algorithm="HS256"),
                        httponly=True, samesite="Lax")
    return response


@app.before_request
def load_user():
    try:
        g.user = jwt.decode(request.cookies.get(COOKIE, ""), JWT_SECRET, algorithms=["HS256"])
    except jwt.InvalidTokenError:
        g.user = None


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        return view(*args, **kwargs) if g.user else redirect(url_for("login"))
    return wrapper


@app.get("/")
def home():
    return redirect(url_for("parcels")) if g.user else render_template("home.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        return render_template("auth.html", mode="register")
    name = request.form.get("name", "").strip()
    password = request.form.get("password", "")
    if not (3 <= len(name) <= 30 and name.replace("-", "").isalnum() and password):
        error = "Use 3 to 30 letters, digits or dashes, and choose a password."
        return render_template("auth.html", mode="register", error=error), 400
    parcel = (name, "Parcel shop", "Welcome kit", "Ready for pickup.")
    try:
        with connect() as conn:
            conn.execute("INSERT INTO users VALUES (?, ?)", (name, generate_password_hash(password)))
            parcel_id = conn.execute(
                "INSERT INTO parcels (recipient, destination, contents, note) VALUES (?, ?, ?, ?)",
                parcel).lastrowid
    except sqlite3.IntegrityError:
        return render_template("auth.html", mode="register", error="This name is taken."), 409
    write_label(parcel_id, *parcel[:3])
    return issue_token(name)


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template("auth.html", mode="login")
    name = request.form.get("name", "").strip()
    with connect() as conn:
        row = conn.execute("SELECT password FROM users WHERE name = ?", (name,)).fetchone()
    if row is None or not check_password_hash(row["password"], request.form.get("password", "")):
        return render_template("auth.html", mode="login", error="Wrong name or password."), 401
    return issue_token(name)


@app.get("/logout")
def logout():
    response = redirect(url_for("home"))
    response.delete_cookie(COOKIE)
    return response


@app.get("/parcels")
@login_required
def parcels():
    with connect() as conn:
        rows = conn.execute("SELECT * FROM parcels WHERE recipient = ?", (g.user.get("sub"),)).fetchall()
    return render_template("parcels.html", parcels=rows)


@app.get("/parcels/<int:parcel_id>")
@login_required
def parcel(parcel_id):
    with connect() as conn:
        row = conn.execute("SELECT * FROM parcels WHERE id = ?", (parcel_id,)).fetchone()
    if row is None:
        abort(404)
    return render_template("parcel.html", parcel=row)


@app.get("/labels")
@login_required
def label():
    name = request.args.get("file", "").replace("../", "")
    try:
        with open(f"{LABEL_DIR}/{name}", "rb") as handle:
            return Response(handle.read(256 * 1024), mimetype="text/plain")
    except (OSError, ValueError):
        return Response("Label not found.\n", status=404, mimetype="text/plain")


@app.route("/admin", methods=["GET", "POST"])
@login_required
def admin():
    if g.user.get("role") != "admin":
        abort(403)
    url, result = request.form.get("url", ""), None
    if request.method == "POST":
        try:
            reply = requests.get(url, timeout=3, allow_redirects=False, stream=True)
            body = reply.raw.read(4096, decode_content=True).decode("utf-8", "replace")
            result = f"HTTP {reply.status_code}\n\n{body}"
        except (requests.RequestException, ValueError) as exc:
            result = f"Request failed: {type(exc).__name__}"
    return render_template("admin.html", url=url, result=result)


@app.get("/healthz")
def healthz():
    return "ok"
