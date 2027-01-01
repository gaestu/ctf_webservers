"""Status Page - five stations about HTTP. All codes come from the seed, so nothing is stored."""
import hashlib
import hmac
import os
from datetime import datetime, timedelta, timezone

from flask import Flask, Response, abort, jsonify, redirect, render_template, request

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024

FLAG = os.environ["FLAG"]
SEED = os.environ["SEED"]

ENTRY = 80  # bytes per entry of the logbook
ENTRIES = 9_000_000
LARGEST_PART = 1024  # bytes per reply, so that nobody can load the server with the logbook
WINDS = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")


def derive(name):
    return hmac.digest(SEED.encode(), name.encode(), hashlib.sha256)


CODES = {derive(f"station-{number}").hex()[:12]: number for number in (2, 3, 4, 5)}
CODE_OF = {number: code for code, number in CODES.items()}
CODE_ENTRY = ENTRIES // 4 + int.from_bytes(derive("entry")[:4]) % (ENTRIES // 2)
REPORT_ETAG = derive("report").hex()[:16]
REPORT_TIME = datetime(2026, 1, 1, 6, tzinfo=timezone.utc) + timedelta(
    minutes=int.from_bytes(derive("time")[:4]) % 400_000)


def require(code, number):
    if CODES.get(code) != number:
        abort(404)


def plain(text, status=200):
    return Response(text + "\n", status, mimetype="text/plain")


@app.errorhandler(404)
def not_found(_):
    return render_template("station.html", number=None), 404


# Station 1: a header of a redirect
@app.get("/")
def home():
    return render_template("station.html", number=1)


@app.get("/lamp-room")
def old_lamp_room():
    response = redirect("/tower/lamp-room")
    response.headers["Lamp-Code"] = CODE_OF[2]
    return response


@app.get("/tower/lamp-room")
def lamp_room():
    return plain("Welcome to the lamp room.")


# The pages of stations 2 to 5
@app.get("/station")
def find_station():
    code = request.args.get("code", "").strip().lower()
    if code not in CODES:
        abort(404)
    return redirect(f"/station/{code}")


@app.get("/station/<code>")
def station(code):
    if code not in CODES:
        abort(404)
    return render_template("station.html", number=CODES[code], code=code, start=CODE_ENTRY * ENTRY, length=ENTRY)


# Station 2: methods. Flask answers all others with 405 and the header Allow.
@app.put("/station/<code>/switch")
def switch_on(code):
    require(code, 2)
    return plain(f"The lamp is lit. Code for station 3: {CODE_OF[3]}")


@app.delete("/station/<code>/switch")
def switch_off(code):
    require(code, 2)
    return plain("The lamp is out.")


# Station 3: content negotiation
@app.get("/station/<code>/weather")
def weather(code):
    require(code, 3)
    accepted = request.accept_mimetypes
    kind = accepted.best_match(["text/html", "application/json"]) if accepted else "text/html"
    if kind == "application/json":
        response = jsonify(wind="SW 5", visibility="good", lamp="lit", code_for_station_4=CODE_OF[4])
    elif kind == "text/html":
        response = Response(render_template("weather.html"))
    else:
        response = plain("Available formats: text/html, application/json", 406)
    response.vary.add("Accept")
    return response


# Station 4: ranges. The logbook is calculated, not stored.
def entry(index):
    if index == CODE_ENTRY:
        text = f"{index:08d} Code for station 5: {CODE_OF[5]}"
    else:
        text = (f"{index:08d} Day {index // 24:06d}, {index % 24:02d}:00. Lamp checked. "
                f"Wind {WINDS[index // 7 % 8]} {index // 5 % 9}.")
    return text.ljust(ENTRY - 1).encode() + b"\n"


@app.get("/station/<code>/logbook")
def logbook(code):
    require(code, 4)
    size = ENTRIES * ENTRY
    wanted = request.range
    if wanted is None or wanted.units != "bytes" or len(wanted.ranges) != 1:
        response = plain("The logbook is too large to send as a whole. Please ask for one part of it.", 403)
    elif (part := wanted.range_for_length(size)) is None:
        response = plain("The logbook has no such part.", 416)
        response.headers["Content-Range"] = f"bytes */{size}"
    else:
        # A server may send less than requested, Content-Range says what it sent.
        start, stop = part[0], min(part[1], part[0] + LARGEST_PART)
        first = start // ENTRY
        data = b"".join(entry(index) for index in range(first, (stop - 1) // ENTRY + 1))
        response = Response(data[start - first * ENTRY:stop - first * ENTRY], 206, mimetype="text/plain")
        response.headers["Content-Range"] = f"bytes {start}-{stop - 1}/{size}"
    response.headers["Accept-Ranges"] = "bytes"
    return response


# Station 5: conditional requests
@app.get("/station/<code>/lamp")
def lamp(code):
    require(code, 5)
    response = plain("The lamp is lit.")
    response.set_etag(REPORT_ETAG)
    response.last_modified = REPORT_TIME
    response.cache_control.no_cache = True
    response.make_conditional(request)
    if response.status_code == 304:
        response.headers["Lamp-Flag"] = FLAG
    return response


@app.get("/healthz")
def healthz():
    return "ok"
