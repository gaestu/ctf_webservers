#!/usr/bin/env python3
"""Solves the challenge from the configuration files alone and compares the answers."""
import os
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from fnmatch import fnmatch
from pathlib import Path, PurePosixPath

sys.path.insert(0, str(Path(__file__).parent / "report"))
from evidence import build  # noqa: E402


def read(files, pattern):
    """The matching files in the order in which the servers load them, with links resolved."""
    for name in sorted(name for name in files if fnmatch(name, pattern)):
        content = files[name]
        if isinstance(content, PurePosixPath):
            name = os.path.normpath(PurePosixPath(name).parent / content)
            content = files.get(name, "")
        yield content


def parse(text):
    """Turns nginx configuration into nested lists: [words, block or None]."""
    tokens = re.findall(r"[{};]|[^\s{};]+", re.sub(r"#.*", "", text))
    root, words = [], []
    stack = [root]
    for token in tokens:
        if token == "{":
            stack[-1].append((words, []))
            stack.append(stack[-1][-1][1])
            words = []
        elif token == "}":
            stack.pop()
        elif token == ";":
            stack[-1].append((words, None))
            words = []
        else:
            words.append(token)
    return root


def value(block, name):
    return next((words[1] for words, _ in block if words[0] == name), None)


def solve_nginx(files, url):
    servers = []
    for pattern in re.findall(r"include /etc/(nginx/(?:conf\.d|sites-enabled)/\S+);", files["nginx/nginx.conf"]):
        for text in read(files, pattern):
            servers += [block for words, block in parse(text) if words == ["server"]]
    public = [block for block in servers if any(words[:2] == ["listen", "80"] for words, _ in block)]
    marked = [block for block in public if (["listen", "80", "default_server"], None) in block]
    assert len(marked) < 2
    unknown = value((marked or public)[0], "server_name")

    host, path = re.fullmatch(r"http://([^/]+)(/.+)", url).groups()
    server = next(block for block in public if value(block, "server_name") == host)
    rules = server + parse(files[f"nginx/{value(server, 'include')}"])
    locations = [(words[1:], block) for words, block in rules if words[0] == "location"]
    prefixes = [(words, block) for words, block in locations if words[0] in ("/", "^~") or words[0].startswith("/")]
    words, block = max((item for item in prefixes if path.startswith(item[0][-1])), key=lambda item: len(item[0][-1]))
    if words[0] != "^~":
        block = next((block for other, block in locations if other[0] == "~*" and re.search(other[1], path, re.I)), block)
    if value(block, "alias"):
        file = value(block, "alias") + path.removeprefix(words[-1])
    else:
        file = (value(block, "root") or value(server, "root")) + path
    wrong = value(server, "root") + os.path.dirname(path)
    assert os.path.dirname(file) != wrong, "the document root of the site is enough"
    return unknown, os.path.dirname(file)


def solve_apache(files):
    hosts = "".join(read(files, "apache2/sites-enabled/*.conf"))
    loaded = {PurePosixPath(name).stem for name in files if fnmatch(name, "apache2/mods-enabled/*.load")}
    old = [name for name, root in re.findall(r"ServerName (\S+)\n.*\n(?:\t#.*\n)?\tDocumentRoot (\S+)", hosts)
           if root.startswith("/var/www/")]
    used = {name for pair in re.findall(r"<IfModule (?:mod_(\w+)\.c|(\w+)_module)>", hosts) for name in pair if name}
    assert len(old) == len(used - loaded) == 1, "the answer is ambiguous"
    everything = "".join(text for name, text in files.items() if name.startswith("apache2/sites-available/"))
    assert len(re.findall(r"DocumentRoot /var/www/", everything)) == 3, "searching for the old path is enough"
    return old[0], (used - loaded).pop() + "_module"


def check(seed):
    files, answers, url = build(str(seed))
    assert build(str(seed)) == (files, answers, url), "the evidence is not reproducible"
    config = {name.removeprefix("config/"): text for name, text in files.items() if name.startswith("config/")}
    unknown, directory = solve_nginx(config, url)
    old, module = solve_apache(config)
    assert answers == {"unknown": unknown, "directory": directory, "old": old, "module": module}, f"seed {seed}"
    first = next(name for name in sorted(config) if name.startswith("nginx/sites-enabled/"))
    assert unknown.split(".")[0] != PurePosixPath(first).name, "the first file is the answer"
    # The server has to find the picture and its page in the pages volume.
    assert f"pages/nginx{directory}/{url.split('/')[-1]}" in files
    return tuple(answers.values())


if __name__ == "__main__":
    with ProcessPoolExecutor(max_workers=min(4, os.cpu_count() or 1)) as pool:
        results = list(pool.map(check, range(200), chunksize=10))
    assert len(set(results)) == len(results), "two seeds have the same answers"
    print(f"ok, {len(results)} seeds")
