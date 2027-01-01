#!/usr/bin/env python3
"""Solves the challenge from the data of the three databases alone and compares the answers."""
import os
import re
import shlex
import sqlite3
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "report"))
from evidence import create  # noqa: E402


def load(text, schemas=()):
    """Runs the CREATE TABLE and INSERT statements in SQLite."""
    db = sqlite3.connect(":memory:")
    for schema in schemas:
        db.execute(f"ATTACH ':memory:' AS {schema}")
    for statement in text.split(";\n"):
        if statement.lstrip().startswith(("CREATE TABLE", "INSERT")):
            db.execute(re.sub(r" REFERENCES \w+\.\w+", "", statement))
    return db


def words(*parts):
    return tuple(re.sub(r"\W+", " ", str(part)).lower() for part in parts)


def read_postgres(text):
    schemas = re.findall(r"^CREATE SCHEMA (\w+);", text, re.M)
    path = re.search(r"SET search_path = (.+);", text)[1].split(", ")
    db = load(text, schemas)
    stock = {words(*row[:3]): row[3] for row in db.execute(
        "SELECT winery, name, vintage, sum(bottles) FROM cellar.wines JOIN cellar.shelves USING (wine_id) GROUP BY wine_id")}
    (schema,) = set(schemas) - set(path)
    (table,) = re.findall(rf"^CREATE TABLE {schema}\.(\w+)", text, re.M)
    ((goods,),) = db.execute(f"SELECT DISTINCT contents FROM {schema}.{table}").fetchall()
    return stock, schema, goods


def read_mariadb(text):
    db = load(text)
    stock = {words(*row[:3]): row[3] for row in db.execute(
        "SELECT producer, label, vintage, sum(quantity) FROM articles JOIN movements USING (article_no) GROUP BY article_no")}
    assert min(stock.values()) == 0, "negative stock"
    tables = set(re.findall(r"^CREATE TABLE (\w+)", text, re.M))
    grants = re.findall(r"^GRANT (.+) ON (\w+) TO guest", text, re.M)
    assert {table for _, table in grants} == tables, "the account does not see all tables"
    (hidden,) = [table for right, table in grants if not right.startswith("SELECT")]
    return stock, hidden


def read_redis(text):
    stock, kinds, expiring = Counter(), {}, []
    for command, *parts in map(shlex.split, text.splitlines()):
        if command == "EXPIRE":
            expiring.append(parts[0])
        elif parts:
            kinds[parts[0]] = {"SET": "string", "INCRBY": "string", "RPUSH": "list", "SADD": "set", "ZADD": "zset",
                               "HSET": "hash", "XADD": "stream"}[command]
            if parts[0].startswith("rack:"):
                for bottles, name in zip(parts[1::2], parts[2::2]):
                    stock[words(*name.split(":"))] += int(bottles)
    (key,) = expiring
    return dict(stock), key, kinds[key]


def solve(files):
    north, schema, goods = read_postgres(files["postgres.sql"])
    harbour, table = read_mariadb(files["mariadb.sql"])
    hill, key, kind = read_redis(files["redis.txt"])

    cellars = [{wine for wine, bottles in cellar.items() if bottles > 0} for cellar in (north, harbour, hill)]
    (bottle,) = set.intersection(*cellars)
    # Wrong approaches: ignore the quantity, ignore the vintage, or leave out a cellar.
    assert len(set(north) & set(harbour) & set(hill)) > 5
    assert len(set.intersection(*({wine[:2] for wine in cellar} for cellar in cellars))) > 5
    assert all(len(cellars[a] & cellars[b]) > 20 for a, b in ((0, 1), (0, 2), (1, 2)))
    return {"bottle": " ".join(bottle), "schema": schema, "goods": goods, "table": table, "key": key, "type": kind}


def check(seed):
    files, answers = create(str(seed))
    assert create(str(seed)) == (files, answers), "the evidence is not reproducible"
    assert solve(files) == {**answers, "bottle": answers["bottle"].lower()}, f"seed {seed}"
    return tuple(answers.values())


if __name__ == "__main__":
    with ProcessPoolExecutor(max_workers=min(4, os.cpu_count() or 1)) as pool:
        results = list(pool.map(check, range(200), chunksize=10))
    assert len(set(results)) == len(results), "two seeds have the same answers"
    print(f"ok, {len(results)} seeds")
