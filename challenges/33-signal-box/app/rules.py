"""The hidden rules of a signal box, and the final requests.

A box behaves like a reverse proxy with a cache. The page explains the kinds of
rules. Their values are different in every session.
"""
import copy
import random
import re
import zlib
from urllib.parse import unquote

TRACKS = ["A", "B", "C", "D"]
METHODS = ["GET", "HEAD", "POST"]
HOSTS = ["north", "harbour", "valley", "summit", "junction", "bridge"]
SECTIONS = ["mail", "coal", "grain", "steel", "timber", "milk", "salt", "parcels"]
STOPS = ["depot", "night", "ramp", "scales", "yard", "platform"]
ENDINGS = ["pdf", "png", "csv", "xml"]
WORDS = ["slow", "local", "express", "empty"]
HEADERS = ["X-Signal", "X-Crew", "X-Lamp", "X-Wagon", "X-Whistle"]
COOKIES = ["shift", "badge", "lever", "ticket"]
PARAMETERS = ["page", "lang", "ref", "sort", "view", "unit"]
VALUES = ["green", "amber", "white", "violet"]
LIFETIMES = range(30, 601, 30)
WEIGHTS = range(10, 91, 10)
KINDS = ["exact", "prefix", "strong"]


def some(rng, values):
    """At least one of the values, but not all."""
    return sorted(rng.sample(values, rng.randint(1, len(values) - 1)))


def bucket(value):
    return zlib.crc32(value.encode()) % 100


def rewrite(path, options):
    if options["decode"]:
        path = unquote(path, errors="replace")
    if options["merge"]:
        path = re.sub("/+", "/", path)
    if options["dots"]:
        parts = path.split("/")[1:]
        kept = []
        for part in parts:
            if part == "..":
                del kept[-1:]
            elif part != ".":
                kept.append(part)
        if parts[-1] in (".", ".."):
            kept.append("")
        path = "/" + "/".join(kept)
    return path


def read_field(request, field):
    """The value of a header or cookie, or an empty text."""
    place, name = field.split(":")
    headers = {key.lower(): value for key, value in request["headers"].items()}
    if place == "header":
        return headers.get(name.lower(), "")
    for part in headers.get("cookie", "").split(";"):
        key, _, value = part.strip().partition("=")
        if key == name:
            return value
    return ""


class Box:
    """The rules of one session and the content of its cache."""

    def __init__(self, rng):
        hosts = [f"{name}.box.example" for name in rng.sample(HOSTS, 3)]
        sections = [f"/{name}/" for name in rng.sample(SECTIONS, 3)]
        stops = [section + stop for section, stop in zip(rng.sample(sections, 2), rng.sample(STOPS, 2))]
        expressions = [rf"\.{rng.choice(ENDINGS)}$", f"/{rng.choice(WORDS)}/"]
        fields = ([f"header:{name}" for name in rng.sample(HEADERS, 3)]
                  + [f"cookie:{name}" for name in rng.sample(COOKIES, 2)])
        parameters = rng.sample(PARAMETERS, 4)

        # Neighbouring rules lead to different tracks, otherwise they could not be told apart
        while True:
            paths = {path: {"kind": rng.choice(KINDS), "track": rng.choice(TRACKS)} for path in sections + stops}
            paths["/"] = {"kind": "prefix", "track": rng.choice(TRACKS)}
            for section in sections:
                paths[section]["kind"] = rng.choice(["prefix", "strong"])
            first, second = rng.sample([track for track in TRACKS if track != paths["/"]["track"]], 2)
            tracks = {rule["track"] for rule in paths.values()} | {first, second}
            if (len(tracks) == 4 and all(paths[section]["track"] != paths["/"]["track"] for section in sections)
                    and all(paths[stop]["track"] != paths[stop[:stop.rindex("/") + 1]]["track"] for stop in stops)):
                break
        self.paths = paths
        self.expressions = [{"pattern": pattern, "ignore_case": rng.random() < 0.5, "track": track}
                            for pattern, track in zip(rng.sample(expressions, 2), (first, second))]
        self.rewriting = {}
        while not any(self.rewriting.values()):
            self.rewriting = {name: rng.random() < 0.5 for name in ("decode", "merge", "dots", "ignore_case")}

        override, by = rng.sample(fields, 2)
        condition = rng.choice(["host", "method"])
        value = rng.choice(VALUES)
        self.override = {"field": override, "value": value, "condition": condition,
                         "allowed": some(rng, hosts if condition == "host" else METHODS), "track": rng.choice(TRACKS)}
        section = rng.choice(sections)
        self.split = {"path": section, "field": by, "weight": rng.choice(WEIGHTS),
                      "track": rng.choice([track for track in TRACKS if track != paths[section]["track"]])}
        self.cache = {"host": rng.random() < 0.5, "parameters": some(rng, parameters),
                      "lifetime": rng.choice(LIFETIMES)}
        self.stored = {}
        self.public = {
            "tracks": TRACKS, "methods": METHODS, "hosts": sorted(hosts), "paths": sorted(paths),
            "expressions": sorted(expressions), "fields": sorted(fields), "override_value": value,
            "parameters": sorted(parameters)}

    def match(self, path):
        """Returns the rule for a path, in the order of nginx."""
        same = str.lower if self.rewriting["ignore_case"] else str
        best = None
        for pattern, rule in self.paths.items():
            if rule["kind"] == "exact":
                if same(path) == same(pattern):
                    return pattern, rule["track"]
            elif same(path).startswith(same(pattern)) and (best is None or len(pattern) > len(best)):
                best = pattern
        if best is None:  # only without a leading slash, which the API refuses
            best = "/"
        if self.paths[best]["kind"] != "strong":
            for rule in self.expressions:
                if re.search(rule["pattern"], path, re.IGNORECASE if rule["ignore_case"] else 0):
                    return rule["pattern"], rule["track"]
        return best, self.paths[best]["track"]

    def choose(self, request, path):
        rule = self.override
        if (read_field(request, rule["field"]) == rule["value"]
                and request[rule["condition"]] in rule["allowed"]):
            return rule["track"]
        pattern, track = self.match(path)
        if pattern == self.split["path"] and bucket(read_field(request, self.split["field"])) >= self.split["weight"]:
            return self.split["track"]
        return track

    def look_up(self, request):
        """Returns the key in the cache, if there is one, and the reply (track, cached)."""
        path = rewrite(request["path"], self.rewriting)
        if request["method"] == "POST":
            return None, (self.choose(request, path), False)
        key = (request["host"] if self.cache["host"] else None, path,
               tuple(request["query"].get(name) for name in self.cache["parameters"]))
        entry = self.stored.get(key)
        if entry and request["time"] - entry[0] < self.cache["lifetime"]:
            return key, (entry[1], True)
        return key, (self.choose(request, path), False)

    def send(self, request):
        """Handles one request and returns (track, cached)."""
        key, reply = self.look_up(request)
        if key and not reply[1]:
            self.stored[key] = request["time"], reply[0]
        return reply

    def run(self, requests):
        """The replies to requests that start with an empty cache."""
        self.stored = {}
        return [self.send(request) for request in requests]

    def simple(self, request):
        """The reply if there were only the path rules."""
        plain = copy.copy(self)
        plain.rewriting = dict.fromkeys(self.rewriting, False)
        return plain.match(request["path"])[1], False

    def reduced(self):
        """Boxes in which one kind of rule is missing."""
        for part, changes in (("rewriting", dict.fromkeys(self.rewriting, False)), ("cache", {"lifetime": 0}),
                              ("override", {"value": None}), ("split", {"weight": 100})):
            other = copy.copy(self)
            setattr(other, part, {**getattr(self, part), **changes})
            yield other

    def variants(self):
        """Boxes in which one value is slightly wrong."""
        def variant(part, **changes):
            other = copy.copy(self)
            setattr(other, part, {**getattr(self, part), **changes})
            return other

        for name, value in self.rewriting.items():
            yield variant("rewriting", **{name: not value})
        yield variant("cache", host=not self.cache["host"])
        for name in self.public["parameters"]:
            yield variant("cache", parameters=sorted({name} ^ set(self.cache["parameters"])))
        for step in (-30, 30):
            yield variant("cache", lifetime=self.cache["lifetime"] + step)
        for step in (-10, 10):
            yield variant("split", weight=self.split["weight"] + step)
        yield variant("override", value=None)
        for value in self.public["hosts"] if self.override["condition"] == "host" else METHODS:
            yield variant("override", allowed=sorted({value} ^ set(self.override["allowed"])))
        for pattern, rule in self.paths.items():
            for kind in KINDS:
                if kind != rule["kind"] and pattern != "/" and (kind != "exact" or not pattern.endswith("/")):
                    yield variant("paths", **{pattern: {**rule, "kind": kind}})
        other = copy.copy(self)
        other.expressions = self.expressions[::-1]
        yield other
        for index, rule in enumerate(self.expressions):
            other = copy.copy(self)
            other.expressions = [dict(entry) for entry in self.expressions]
            other.expressions[index]["ignore_case"] = not rule["ignore_case"]
            yield other


# --- Final requests ----------------------------------------------------------

def noisy(rng, path):
    """Writes a path in another way. The rules decide whether it stays the same path."""
    at = rng.choice([index for index, sign in enumerate(path) if sign == "/"])
    choice = rng.randrange(5)
    if choice == 0:
        return path[:at] + "/" + path[at:]
    if choice == 1:
        return path[:at] + rng.choice(["/.", f"/{rng.choice(STOPS)}/.."]) + path[at:]
    letters = [index for index, sign in enumerate(path) if sign.isalpha()]
    if not letters:
        return path
    at = rng.choice(letters)
    if choice == 2:
        return f"{path[:at]}%{ord(path[at]):02X}{path[at + 1:]}"
    return path[:at] + path[at:].split("/")[0].upper() + path[at + len(path[at:].split("/")[0]):]


def candidate(rng, box, earlier, time):
    """A new request, or a variation of an earlier one."""
    public, lifetime = box.public, box.cache["lifetime"]
    if earlier and rng.random() < 0.65:
        request = copy.deepcopy(rng.choice(earlier[-7:]))
        for change in rng.sample(range(6), rng.choice([1, 1, 2])):
            if change == 0:
                request["host"] = rng.choice(public["hosts"])
            elif change == 1:
                request["method"] = rng.choice(METHODS)
            elif change == 2:
                request["query"][rng.choice(public["parameters"])] = str(rng.randint(1, 9))
            elif change == 3:
                request["headers"] = fields(rng, box)
            elif change == 4:
                request["path"] = noisy(rng, request["path"])
    else:
        ending = next(text for text in public["expressions"] if text.startswith("\\"))[1:-1]
        word = next(text for text in public["expressions"] if text.startswith("/"))
        path = rng.choice(public["paths"] + [box.split["path"]] * 2)
        if path.endswith("/"):
            path += rng.choice(["", "", word[1:]]) + rng.choice(STOPS) + str(rng.randint(1, 9))
            path += rng.choice(["", "", ending])
        else:
            path += rng.choice(["", "", "-2", "/1", ending])
        if rng.random() < 0.4:
            path = noisy(rng, path)
        request = {"method": rng.choice(["GET", "GET", "GET", "HEAD", "POST"]), "host": rng.choice(public["hosts"]),
                   "path": path, "query": {name: str(rng.randint(1, 9)) for name in
                                           rng.sample(public["parameters"], rng.randint(1, 3))},
                   "headers": fields(rng, box)}
    request["time"] = time + rng.choice([rng.randint(1, 20), rng.randint(1, 20), lifetime // 3,
                                         lifetime - rng.randint(1, 15), lifetime + rng.randint(0, 15)])
    return request


def fields(rng, box):
    """Headers and cookies, often with a value that matters."""
    headers, cookies = {}, []
    for field in box.public["fields"]:
        if rng.random() < 0.55:
            place, name = field.split(":")
            value = box.public["override_value"] if rng.random() < 0.45 else f"{rng.choice(VALUES)}-{rng.randint(1, 99)}"
            if place == "header":
                headers[name] = value
            else:
                cookies.append(f"{name}={value}")
    if cookies:
        headers["Cookie"] = "; ".join(cookies)
    return headers


def draft(rng, box):
    """Sixteen requests. Each one is the best of several for showing wrong ideas about the rules."""
    box.stored, requests, replies, time = {}, [], [], rng.randint(0, 500)
    hidden = list(box.variants())  # wrong boxes that gave the right replies so far
    for other in hidden:
        other.stored = {}
    while len(requests) < 16:
        best = None
        for _ in range(14):
            request = candidate(rng, box, requests, time)
            _, reply = box.look_up(request)
            wanted = reply[1] and sum(cached for _, cached in replies) < 5
            score = (sum(other.look_up(request)[1] != reply for other in hidden)
                     + 1.2 * (reply != box.simple(request)) + 2 * wanted + (reply[0] not in {track for track, _ in replies})
                     - sum(request["path"] == other["path"] for other in requests) / 3 + rng.random())
            if best is None or score > best[0]:
                best = score, request
        request = best[1]
        reply = box.send(request)
        hidden = [other for other in hidden if other.send(request) == reply]
        requests.append(request)
        replies.append(reply)
        time = request["time"]
    return requests, replies


def final_requests(rng, box):
    """Returns (requests, replies). Every kind of rule matters, and path rules alone explain at most six replies."""
    while True:
        requests, replies = draft(rng, box)
        other_rules = sum(box.simple(request) != reply for request, reply in zip(requests, replies))
        hits = sum(cached for _, cached in replies)
        if ({track for track, _ in replies} == set(TRACKS) and 3 <= hits <= 10 and other_rules >= 10
                and all(other.run(requests) != replies for other in box.reduced())):
            return requests, replies


def create(seed):
    """Returns the box and a generator for its final requests."""
    rng = random.Random(seed)
    return Box(rng), rng
