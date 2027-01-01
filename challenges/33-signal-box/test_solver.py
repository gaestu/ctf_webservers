#!/usr/bin/env python3
"""Solves random sessions with the public API alone, and counts the test requests.

The model below follows the text of the page. It does not use app/rules.py.

Usage: test_solver.py [NUMBER OF SESSIONS] [URL]
Without a URL, the application runs inside this process (needs Flask).
"""
import json
import os
import random
import re
import sys
import urllib.error
import urllib.request
import zlib
from collections import Counter
from itertools import combinations, product
from pathlib import Path
from urllib.parse import unquote


class Remote:
    def __init__(self, url):
        self.url = url.rstrip("/")

    def post(self, path, body=None):
        request = urllib.request.Request(self.url + path, json.dumps(body or {}).encode(),
                                         {"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.load(response)


class Local:
    def __init__(self, seed):
        os.environ.update(FLAG="flag-for-the-test", SEED=seed)
        sys.path.insert(0, str(Path(__file__).parent / "app"))
        import app
        app.PER_ADDRESS = app.TOTAL = 10**6
        self.client = app.app.test_client()

    def post(self, path, body=None):
        response = self.client.post(path, json=body or {})
        assert response.status_code < 300, response.get_json()
        return response.get_json()


# --- Model of the box --------------------------------------------------------

def bucket(value):
    return zlib.crc32(value.encode()) % 100


def rewrite(path, decode, merge, dots):
    if decode:
        path = unquote(path)
    while merge and "//" in path:
        path = path.replace("//", "/")
    if dots:
        result, segments = [], path[1:].split("/")
        for position, segment in enumerate(segments):
            last = position == len(segments) - 1
            if segment == "..":
                result = result[:-1]
            if segment not in (".", ".."):
                result.append(segment)
            elif last:
                result.append("")
        path = "/" + "/".join(result)
    return path


def fields_of(request):
    values = {f"header:{name}": value for name, value in request.get("headers", {}).items()}
    for pair in request.get("headers", {}).get("Cookie", "").split("; "):
        name, _, value = pair.partition("=")
        values[f"cookie:{name}"] = value
    return values


def match(path, kinds, expressions, ignore_case):
    """Returns the rule in the order of nginx. expressions: [(pattern, ignores case)]"""
    def fold(text):
        return text.lower() if ignore_case else text
    for rule, kind in kinds.items():
        if kind == "=" and fold(rule) == fold(path):
            return rule
    longest = max((rule for rule, kind in kinds.items() if kind != "=" and fold(path).startswith(fold(rule))), key=len)
    if kinds[longest] != "^~":
        for pattern, any_case in expressions:
            if re.search(pattern, path, re.I if any_case else 0):
                return pattern
    return longest


class Solver:
    def __init__(self, api, rng):
        self.api, self.rng, self.used, self.time, self.fresh = api, rng, 0, 0, 0
        session = api.post("/api/sessions")
        self.base, self.plan = f"/api/sessions/{session['token']}", session["plan"]
        self.log = []

    def send(self, **request):
        request = {"method": "POST", "host": self.plan["hosts"][0], "time": self.time, **request}
        self.time = request["time"]
        reply = self.api.post(self.base + "/tests", request)
        self.used += 1
        self.log.append((request, (reply["track"], reply["cached"])))
        return reply["track"], reply["cached"]

    def narrow(self, ideas, tests, predict, send):
        """Sends the test that splits the remaining ideas best, until no test splits them."""
        while True:
            best = None
            for entry in tests() if callable(tests) else tests:
                groups = Counter(predict(idea, entry) for idea in ideas)
                score = sum(count * count for count in groups.values())
                if len(groups) > 1 and (best is None or score < best[0]):
                    best = score, entry
            if best is None:
                return ideas[0]
            result = send(best[1])
            ideas = [idea for idea in ideas if predict(idea, best[1]) == result]
            assert ideas, "the replies contradict the model"

    def learn_paths(self):
        paths, expressions = self.plan["paths"], self.plan["expressions"]
        ending = next(text for text in expressions if text.startswith("\\"))[1:-1]
        word = next(text for text in expressions if text.startswith("/"))
        self.tracks = {path: self.send(path=path)[0] for path in paths}
        self.tracks["\\" + ending + "$"] = self.send(path="/q" + ending)[0]
        self.tracks[word] = self.send(path=word + "q")[0]

        kinds = [dict(zip(paths, choice)) for choice in product(*(
            ["prefix"] if path == "/" else ["prefix", "^~"] if path.endswith("/") else ["=", "prefix", "^~"]
            for path in paths))]
        orders = [[(a, x), (b, y)] for a, b in (expressions, expressions[::-1]) for x in (0, 1) for y in (0, 1)]
        tests = []
        for path in paths:
            start = path if path.endswith("/") else path + "/"
            tests += [start + "q", start + "q" + ending, start + word[1:] + "q", start + word[1:] + "q" + ending,
                      start + "q" + ending.upper(), start + word[1:].upper() + "q", path + "q", path + ending]
        self.kinds, self.expressions = self.narrow(
            list(product(kinds, orders)), tests, lambda idea, path: self.tracks[match(path, *idea, False)],
            lambda path: self.send(path=path)[0])

        tests = []
        for path in paths:
            if path != "/":
                coded = f"/%{ord(path[1]):02x}{path[2:]}"
                tests += [coded, "/" + path, "/q/.." + path, "/." + path, path.upper(), "//" + coded[1:],
                          "/q/.." + path.upper(), "/q/../" + path, "/q/.." + coded, "//" + path.upper()[1:]]
        self.rewriting = self.narrow(
            list(product([False, True], repeat=4)), tests,
            lambda idea, path: self.tracks[match(rewrite(path, *idea[:3]), self.kinds, self.expressions, idea[3])],
            lambda path: self.send(path=path)[0])

    def learn_split(self):
        fields, sections = self.plan["fields"], [p for p in self.plan["paths"] if p.endswith("/") and p != "/"]
        ideas = [(section, field, limit, track) for section in sections for field in fields
                 for limit in range(10, 100, 10) for track in self.plan["tracks"] if track != self.tracks[section]]
        value_in = {}
        for number in range(5000):
            value_in.setdefault(bucket(f"v{number}") // 10, f"v{number}")
        tests = [(section, [self.rng.randrange(10) for _ in fields]) for section in sections for _ in range(100)]
        tests += [(section, [9] * len(fields)) for section in sections]

        def predict(idea, entry):
            section, field, limit, track = idea
            number = entry[1][fields.index(field)]
            return track if section == entry[0] and number * 10 >= limit else self.tracks[entry[0]]

        self.split = self.narrow(ideas, tests, predict, lambda entry: self.send(
            path=entry[0] + "q", headers=self.headers({f: value_in[n] for f, n in zip(fields, entry[1])}))[0])

    @staticmethod
    def headers(values):
        headers = {name[7:]: value for name, value in values.items() if name.startswith("header:")}
        cookies = "; ".join(f"{name[7:]}={value}" for name, value in values.items() if name.startswith("cookie:"))
        return headers | ({"Cookie": cookies} if cookies else {})

    def learn_override(self):
        plan = self.plan
        fields = [field for field in plan["fields"] if field != self.split[1]]
        allowed = [(kind, set(some)) for kind in ("hosts", "methods") for size in (1, 2)
                   for some in combinations(plan[kind], size)]
        ideas = list(product(fields, allowed, plan["tracks"]))
        groups = [some for size in range(1, len(fields) + 1) for some in combinations(fields, size)]
        places = [path for path in plan["paths"] if path.endswith("/")]
        tests = list(product(groups, plan["hosts"], plan["methods"], places))

        def predict(idea, entry):
            (field, (kind, values), track), (group, host, method, path) = idea, entry
            active = field in group and (host if kind == "hosts" else method) in values
            return track if active else self.tracks[path]

        def send(entry):
            group, host, method, path = entry
            self.fresh += 1  # a new path every time, so that the cache does not matter
            return self.send(path=f"{path}new{self.fresh}", host=host, method=method,
                             headers=self.headers({field: plan["override_value"] for field in group}))[0]

        self.override = self.narrow(ideas, tests, predict, send)

    def learn_cache(self):
        hosts, names = self.plan["hosts"], self.plan["parameters"]
        groups = [some for size in (1, 2, 3) for some in combinations(names, size)]
        ideas = [(host, some, lifetime, {}) for host in (False, True) for some in groups for lifetime in range(30, 601, 30)]

        def key(idea, entry):
            return entry["host"] if idea[0] else "", tuple(entry["query"][name] for name in idea[1])

        def predict(idea, entry):
            stored = idea[3].get(key(idea, entry))
            return stored is not None and entry["time"] - stored < idea[2]

        def tests():
            queries = [dict.fromkeys(names, "1")] if not sent else [sent[-1]["query"]]
            for some in groups if sent else []:
                queries.append(queries[0] | {name: str(len(sent) + 1) for name in some})
            for query, host, wait in product(queries, hosts[:2], [0, *range(30, 600, 30)] if sent else [0]):
                yield {"method": "GET", "path": "/cache", "host": host, "query": query, "time": self.time + wait}

        def send(entry):
            nonlocal ideas
            expected = [predict(idea, entry) for idea in ideas]
            cached = self.send(**entry)[1]
            ideas = [idea for idea, guess in zip(ideas, expected) if guess == cached]
            for idea in ideas:
                if not cached:
                    idea[3][key(idea, entry)] = entry["time"]
            sent.append(entry)

        sent = []
        send(next(tests()))
        while len(ideas) > 1:
            best = None
            for entry in tests():
                hits = sum(predict(idea, entry) for idea in ideas)
                score = max(hits, len(ideas) - hits)
                if score < len(ideas) and (best is None or score < best[0]):
                    best = score, entry
            if best is None:
                break
            send(best[1])
        self.cache = ideas[0]

    def predict(self, requests, rules=("rewriting", "cache", "override", "split")):
        """The replies to requests that start with an empty cache. Leaving out rules shows that they matter."""
        stored, replies = {}, []
        for request in requests:
            path, values = request["path"], fields_of(request)
            if "rewriting" in rules:
                path = rewrite(path, *self.rewriting[:3])
            key = (request["host"] if self.cache[0] else "", path,
                   tuple(request.get("query", {}).get(name) for name in self.cache[1]))
            entry = stored.get(key) if request["method"] != "POST" and "cache" in rules else None
            if entry and request["time"] - entry[0] < self.cache[2]:
                replies.append((entry[1], True))
                continue
            field, (kind, allowed), track = self.override
            if not ("override" in rules and values.get(field) == self.plan["override_value"]
                    and request["host" if kind == "hosts" else "method"] in allowed):
                rule = match(path, self.kinds, self.expressions, "rewriting" in rules and self.rewriting[3])
                track = self.tracks[rule]
                section, field, limit, second = self.split
                if "split" in rules and rule == section and bucket(values.get(field, "")) >= limit:
                    track = second
            if request["method"] != "POST":
                stored[key] = request["time"], track
            replies.append((track, False))
        return replies

    def solve(self):
        self.learn_paths()
        self.learn_split()
        self.learn_override()
        self.learn_cache()
        contradictions = sum(a != reply for a, (_, reply) in zip(self.predict([r for r, _ in self.log]), self.log))
        requests = self.api.post(self.base + "/finish")["requests"]
        replies = self.predict(requests)
        answer = [{"track": track, "cached": cached} for track, cached in replies]
        result = self.api.post(self.base + "/answer", {"replies": answer})
        partial = {left_out: self.predict(requests, [rule for rule in ("rewriting", "cache", "override", "split")
                                                     if rule != left_out]) == replies
                   for left_out in ("rewriting", "cache", "override", "split")}
        plain = sum(a == b for a, b in zip(self.predict(requests, ()), replies))
        return result, contradictions, replies, partial, plain


if __name__ == "__main__":
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 200
    api = Remote(sys.argv[2]) if len(sys.argv) > 2 else Local("test-seed")
    solved, used, plain_best, lucky, hits = 0, [], 0, Counter(), []
    for number in range(count):
        solver = Solver(api, random.Random(number))
        try:
            result, contradictions, replies, partial, plain = solver.solve()
        except (AssertionError, urllib.error.HTTPError) as error:
            print(f"session {number}: stopped after {solver.used} tests: {error}")
            continue
        used.append(solver.used)
        if not result["correct"]:
            print(f"session {number}: wrong, {solver.used} tests, {contradictions} contradictions")
            continue
        assert result["flag"] and result["tests_used"] == solver.used
        solved += 1
        assert {track for track, _ in replies} == set("ABCD") and {cached for _, cached in replies} == {True, False}
        lucky.update(rule for rule, same in partial.items() if same)
        plain_best = max(plain_best, plain)
        hits.append(sum(cached for _, cached in replies))
    print(f"solved {solved} of {count} sessions")
    if used:
        print(f"  test requests: {min(used)} to {max(used)}, {sum(used) / len(used):.1f} on average")
    if solved:
        print(f"  path rules alone explain at most {plain_best} of 16 replies, {min(hits)} to {max(hits)} come from the cache")
        print(f"  still correct without one kind of rule: {dict(lucky) or 'never'}")
    sys.exit(solved < count * 0.95)
