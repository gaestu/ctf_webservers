"""Halden Library catalogue - intentionally vulnerable training application."""
import os

import psycopg
from flask import Flask, render_template, request

app = Flask(__name__)
DATABASE_URL = os.environ["DATABASE_URL"]


def run_query(sql):
    with psycopg.connect(DATABASE_URL, connect_timeout=3) as conn:
        conn.read_only = True
        # prepare=True only accepts a single statement. This keeps the shared
        # instance stable: nobody can append COMMIT or ALTER ROLE.
        return conn.execute(sql, prepare=True).fetchmany(100)


@app.get("/")
def search():
    term = request.args.get("q", "").replace("\x00", "")
    rows, error = [], None
    if term:
        sql = f"SELECT title, author, year, shelf FROM books WHERE title ILIKE '%{term}%' ORDER BY title"
        try:
            rows = run_query(sql)
        except psycopg.Error as exc:
            error = str(exc)
    return render_template("search.html", term=term, rows=rows, error=error), 500 if error else 200


@app.get("/healthz")
def healthz():
    run_query("SELECT 1")
    return "ok"
