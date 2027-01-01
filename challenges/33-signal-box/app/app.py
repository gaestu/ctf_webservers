"""Signal Box - an unknown proxy configuration that answers a few test requests."""
import hashlib
import hmac
import os
import re
import secrets
import threading
import time
from collections import OrderedDict

from flask import Flask, jsonify, render_template, request

from rules import HOSTS, METHODS, TRACKS, create, final_requests

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024
app.json.sort_keys = False

FLAG = os.environ["FLAG"]
SEED = os.environ["SEED"].encode()
TESTS = 60
LIFETIME = 2 * 3600
# The limits keep the memory small. All sessions live in one process.
PER_ADDRESS, TOTAL = 60, 2000

sessions = OrderedDict()  # by token, the oldest first
lock = threading.Lock()


class Problem(Exception):
    """An invalid call. It does not count as a test request."""

    def __init__(self, text, status=400):
        self.text, self.status = text, status


@app.errorhandler(Problem)
def show_problem(problem):
    return jsonify(error=problem.text), problem.status


class Session:
    def __init__(self, token, address):
        # The token alone says nothing about the rules, because the seed is secret.
        digest = hmac.new(SEED, token.encode(), hashlib.sha256).hexdigest()
        self.box, self.rng = create(digest)
        self.address, self.created = address, time.monotonic()
        self.lock = threading.Lock()
        self.phase, self.tests, self.time = "testing", 0, 0
        self.final = self.replies = self.correct = None

    def state(self):
        state = {"phase": self.phase, "tests_used": self.tests, "tests_left": TESTS - self.tests,
                 "time": self.time, "plan": self.box.public}
        if self.final:
            state["requests"] = self.final
        if self.correct is not None:
            state |= self.result()
        return state

    def result(self):
        return {"correct": self.correct, "tests_used": self.tests} | ({"flag": FLAG} if self.correct else {})


def open_session():
    # The gateway sets X-Forwarded-For to the address of the participant.
    address = request.headers.get("X-Forwarded-For", request.remote_addr or "").split(",")[-1].strip()
    with lock:
        now = time.monotonic()
        while sessions and now - next(iter(sessions.values())).created > LIFETIME:
            sessions.popitem(last=False)
        own = [token for token, session in sessions.items() if session.address == address]
        if len(own) >= PER_ADDRESS:
            finished = next((token for token in own if sessions[token].phase == "finished"), None)
            if not finished:
                raise Problem("Too many open sessions from your address. Finish one, or wait.", 429)
            del sessions[finished]
        if len(sessions) >= TOTAL:
            raise Problem("Too many sessions. Try again later.", 503)
        token = secrets.token_hex(12)
        sessions[token] = session = Session(token, address)
    return token, session


def find(token):
    with lock:
        session = sessions.get(token)
        if not session or time.monotonic() - session.created > LIFETIME:
            raise Problem("Unknown or expired session.", 404)
        return session


def read_json():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise Problem("Send a JSON object.")
    return data


def read_test(data, earliest):
    """Checks a test request and returns a clean copy."""
    unknown = set(data) - {"method", "host", "path", "query", "headers", "time"}
    if unknown:
        raise Problem(f"Unknown field: {sorted(unknown)[0][:40]}")
    method, host, path, moment = (data.get(key) for key in ("method", "host", "path", "time"))
    if method not in METHODS:
        raise Problem(f"method must be one of {', '.join(METHODS)}.")
    if not isinstance(host, str) or host not in [f"{name}.box.example" for name in HOSTS]:
        raise Problem("host must be one of the hosts in the plan.")
    if not isinstance(path, str) or not re.fullmatch(r"/[!-~]{0,199}", path) or set(path) & set("?#"):
        raise Problem("path must start with / and have up to 200 visible ASCII characters without ? and #.")
    if type(moment) is not int or not earliest <= moment <= 10**9:
        raise Problem(f"time must be a whole number from {earliest} to {10**9}.")
    clean = {"method": method, "host": host, "path": path, "time": moment}
    for key in ("query", "headers"):
        values = data.get(key, {})
        if (not isinstance(values, dict) or len(values) > 12
                or not all(isinstance(value, str) and len(value) <= 200 and len(name) <= 60
                           for name, value in values.items())):
            raise Problem(f"{key} must be an object with up to 12 short texts.")
        clean[key] = values
    if len({name.lower() for name in clean["headers"]}) < len(clean["headers"]):
        raise Problem("headers contains a name twice.")
    return clean


@app.get("/")
def home():
    return render_template("home.html", tests=TESTS)


@app.post("/api/sessions")
def start():
    token, session = open_session()
    return jsonify({"token": token} | session.state()), 201


@app.get("/api/sessions/<token>")
def show(token):
    session = find(token)
    with session.lock:
        return jsonify(session.state())


@app.post("/api/sessions/<token>/tests")
def test(token):
    session, data = find(token), read_json()
    with session.lock:
        if session.phase != "testing":
            raise Problem("The test phase is over.", 409)
        if session.tests >= TESTS:
            raise Problem("No test requests left.", 409)
        entry = read_test(data, session.time)
        if entry["host"] not in session.box.public["hosts"]:
            raise Problem("host must be one of the hosts in the plan.")
        track, cached = session.box.send(entry)
        session.tests += 1
        session.time = entry["time"]
        return jsonify(track=track, cached=cached, tests_left=TESTS - session.tests)


@app.post("/api/sessions/<token>/finish")
def finish(token):
    session = find(token)
    with session.lock:
        if session.phase == "testing":
            session.final, session.replies = final_requests(session.rng, session.box)
            session.phase = "answering"
        return jsonify(session.state())


@app.post("/api/sessions/<token>/answer")
def answer(token):
    session, data = find(token), read_json()
    with session.lock:
        if session.phase == "testing":
            raise Problem("End the test phase first.", 409)
        if session.phase == "finished":
            raise Problem("This session already has an answer.", 409)
        replies = data.get("replies")
        if (not isinstance(replies, list) or len(replies) != len(session.replies)
                or not all(isinstance(entry, dict) and entry.get("track") in TRACKS
                           and isinstance(entry.get("cached"), bool) for entry in replies)):
            raise Problem(f'replies must be a list of {len(session.replies)} objects like '
                          '{"track": "A", "cached": false}.')
        session.correct = [(entry["track"], entry["cached"]) for entry in replies] == session.replies
        session.phase = "finished"
        return jsonify(session.result())


@app.get("/healthz")
def healthz():
    return "ok"
