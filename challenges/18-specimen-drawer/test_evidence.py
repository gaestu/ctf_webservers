#!/usr/bin/env python3
"""Solves the challenge from the documents alone and compares the answers."""
import json
import os
import re
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "report"))
from evidence import create, subject  # noqa: E402


def read(text):
    return [json.loads(line) for line in text.splitlines()]


def paths(value, prefix=""):
    """Returns the names of all fields, with the path to nested ones."""
    if not isinstance(value, dict):
        return set()
    found = set()
    for key, inner in value.items():
        if not key.startswith("$"):
            found |= {prefix + key} | paths(inner, f"{prefix}{key}.")
    return found


def species(doc):
    if "taxonomy" in doc:
        return f"{doc['taxonomy']['genus']} {doc['taxonomy']['species']}"
    return doc.get("species") or doc.get("name") or " ".join(doc["scientific_name"])


def is_beetle(doc):
    order = doc.get("order") or doc.get("group") or doc["taxonomy"]["order"]
    return order.lower() in ("coleoptera", "beetle")


def collectors(doc):
    if "collectors" in doc:
        return doc["collectors"]
    who = doc.get("collector") or doc.get("finder") or doc["collected"]["by"]
    return [f"{who['first']} {who['last']}" if isinstance(who, dict) else " ".join(who.split(", ")[::-1])]


def year(doc):
    if "year" in doc:
        return int(doc["year"])
    if "when" in doc:
        return doc["when"]["year"]
    return int(re.search(r"\d{4}", doc.get("date") or doc["collected"]["on"]["$date"])[0])


def solve(files, person, wanted):
    specimens, drawers, loans, photos = (read(files[f"{name}.json"]) for name in ("specimens", "drawers", "loans", "photos"))
    by_id = {doc["_id"]: doc for doc in specimens}
    assert len(by_id) == len(specimens)

    found = [doc for doc in specimens if is_beetle(doc) and person in collectors(doc) and year(doc) == wanted]
    styles = Counter(doc["entered_by"] for doc in found)
    assert len(styles) == 5 and min(styles.values()) >= 2, f"not every notation matters: {styles}"

    usage = Counter(path for doc in specimens for path in paths(doc))
    (field,) = [path for path, number in usage.items() if number == 1]
    assert sorted(usage.values())[1] >= 5, "another field is rare as well"
    assert "." in field, "the field is not nested"

    placed = [number for drawer in drawers for number in drawer["contents"]]
    assert sorted(placed) == sorted(by_id), "a specimen is not in exactly one drawer"
    variety = {drawer["_id"]: len({species(by_id[number]) for number in drawer["contents"]}) for drawer in drawers}
    (drawer, most), (_, second) = Counter(variety).most_common(2)
    assert most >= second + 3, "the drawer does not stand out"
    # Wrong approaches: count the specimens, or only look at the field "species".
    assert max(drawers, key=lambda row: len(row["contents"]))["_id"] != drawer
    simple = {row["_id"]: len({str(by_id[number].get("species")) for number in row["contents"]}) for row in drawers}
    assert max(simple, key=simple.get) != drawer

    references = defaultdict(list)
    for doc in loans + photos:
        references[doc["_id"]] = doc.get("specimens") or [doc["specimen"]]
    (document,) = [name for name, numbers in references.items() if any(int(number) not in by_id for number in numbers)]
    assert sum(any(number not in by_id for number in numbers) for numbers in references.values()) > 5
    return {"count": str(len(found)), "field": field.rpartition(".")[2], "drawer": drawer, "document": document}


def check(seed):
    files, answers = create(str(seed))
    assert create(str(seed)) == (files, answers), "the evidence is not reproducible"
    assert solve(files, *subject(str(seed))) == answers, f"seed {seed}"
    return tuple(answers.values())


if __name__ == "__main__":
    with ProcessPoolExecutor(max_workers=min(4, os.cpu_count() or 1)) as pool:
        results = list(pool.map(check, range(200), chunksize=10))
    assert len(set(results)) == len(results), "two seeds have the same answers"
    print(f"ok, {len(results)} seeds")
