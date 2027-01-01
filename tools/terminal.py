#!/usr/bin/env python3
"""Runs one command in the browser terminal of a challenge and prints the output.

For AI agents and scripts that cannot use a browser. This file works on its own:

    export CTF_PASSWORD=...
    python3 terminal.py http://203.0.113.5:8005 'ls -l /srv/evidence'

Every call starts a new shell. Needs Python 3.9 or newer and no packages.
"""
import argparse
import base64
import json
import os
import re
import secrets
import socket
import ssl
import struct
import sys
import time
from urllib.parse import urlsplit


def connect(url, user, password, timeout):
    """Opens the WebSocket of the terminal and returns it as a file and a socket."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        sys.exit("The address must look like http://203.0.113.5:8005")
    connection = socket.create_connection((parts.hostname, parts.port or (443 if parts.scheme == "https" else 80)), 15)
    if parts.scheme == "https":
        connection = ssl.create_default_context().wrap_socket(connection, server_hostname=parts.hostname)
    login = base64.b64encode(f"{user}:{password}".encode()).decode()
    connection.sendall("\r\n".join((
        "GET /shell/ws HTTP/1.1", f"Host: {parts.netloc}", f"Origin: {parts.scheme}://{parts.netloc}",
        f"Authorization: Basic {login}", "Connection: Upgrade", "Upgrade: websocket", "Sec-WebSocket-Version: 13",
        f"Sec-WebSocket-Key: {base64.b64encode(os.urandom(16)).decode()}", "Sec-WebSocket-Protocol: tty",
        "", "")).encode())
    connection.settimeout(timeout)
    stream = connection.makefile("rb")
    status = stream.readline().decode(errors="replace").split(" ")
    while stream.readline().strip():
        pass
    if status[1:2] != ["101"]:
        reason = {"401": "wrong password", "404": "this challenge has no terminal"}.get("".join(status[1:2]), "no terminal")
        sys.exit(f"Connection refused: {reason} (HTTP {''.join(status[1:2])})")
    return connection, stream


def send(connection, data, kind=2):
    size, mask = len(data), os.urandom(4)
    head = struct.pack("!BB", 128 | kind, 128 | size) if size < 126 else struct.pack("!BBH", 128 | kind, 254, size)
    connection.sendall(head + mask + bytes(byte ^ mask[i % 4] for i, byte in enumerate(data)))


def receive(connection, stream):
    """Returns the output of the terminal, piece by piece."""
    while len(head := stream.read(2)) == 2:
        size = head[1] & 127
        if size > 125:
            size = int.from_bytes(stream.read(2 if size == 126 else 8), "big")
        data, kind = stream.read(size), head[0] & 15
        if kind == 8:
            return
        if kind == 9:
            send(connection, data, 10)
        elif kind in (0, 1, 2) and data[:1] == b"0":
            yield data[1:]


def run(url, user, password, command, timeout):
    connection, stream = connect(url, user, password, timeout)
    mark = secrets.token_hex(8)
    code = base64.b64encode(command.encode()).decode()
    # The echo of this line contains "%s" where the real marks contain the random text.
    line = (f"stty -echo -opost; printf 'begin-%s\\n' {mark}; bash -c \"$(echo {code} | base64 -d)\" < /dev/null 2>&1 | cat; "
            f"printf 'end-%s-%s;' {mark} ${{PIPESTATUS[0]}}\r").encode()
    send(connection, json.dumps({"AuthToken": "", "columns": 200, "rows": 50}).encode())
    pieces = receive(connection, stream)
    next(pieces, None)  # the prompt: before it, the terminal would cut long input
    for start in range(0, len(line), 1000):
        send(connection, b"0" + line[start:start + 1000])
    output, begin, end = b"", f"begin-{mark}\n".encode(), re.compile(rf"end-{mark}-(\d+);".encode())
    deadline = time.monotonic() + timeout
    for piece in pieces:
        output += piece
        if found := end.search(output, max(0, len(output) - len(piece) - 64)):
            return output[output.index(begin) + len(begin):found.start()], int(found[1])
        if time.monotonic() > deadline:
            raise TimeoutError
    sys.exit("The terminal closed the connection.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Runs one command in the browser terminal of a challenge.")
    parser.add_argument("url", help="address of the challenge, such as http://203.0.113.5:8005")
    parser.add_argument("command", help="shell command, or - to read it from standard input")
    parser.add_argument("--user", default="guest")
    parser.add_argument("--timeout", type=float, default=60, help="seconds (default: 60)")
    arguments = parser.parse_args()
    if "CTF_PASSWORD" not in os.environ:
        sys.exit("Set CTF_PASSWORD to the terminal password.")
    try:
        text, status = run(arguments.url, arguments.user, os.environ["CTF_PASSWORD"],
                           sys.stdin.read() if arguments.command == "-" else arguments.command, arguments.timeout)
    except TimeoutError:
        sys.exit("No answer in time.")
    except OSError as error:
        sys.exit(f"Connection failed: {error}")
    sys.stdout.buffer.write(text)
    sys.exit(status)
