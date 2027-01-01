"""Starts the processes of the news site and restarts each one that ends.

It runs as root, so that participants can neither stop it nor read the plan. All
other processes run as the user of the terminal. The supervisor keeps the sockets
and files open, so a restarted process gets exactly the same ones.
"""
import fcntl
import json
import os
import signal
import socket
import sys
import time

GUEST, USERS = 405, 100
PROGRAMS = "/usr/lib/news/"
SERVICES = [
    ["/usr/sbin/nginx", "-c", "/etc/nginx/news.conf"],
    ["/usr/bin/ttyd", "--port=7681", "--base-path=/shell", "--writable", "--check-origin", "--max-clients=30",
     "--cwd=/srv/news", "bash", "--login"],
]
ENVIRONMENT = {"PATH": "/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin", "LANG": "C.UTF-8", "HOME": "/var/empty"}


def listen(port):
    os.seteuid(GUEST)  # the owner of the socket is visible in /proc/net/tcp
    server = socket.socket()
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(("127.0.0.1", port))
    server.listen(16)
    os.seteuid(0)
    return server.detach()


def open_file(path, first, line, size, deleted):
    """Writes a file that participants can read but not change."""
    with open(path, "w") as file:
        file.write(first + "\n")
        number = 0
        while file.tell() < size:
            file.write("".join(f"{line} {number + index}\n" for index in range(1000)))
            number += 1000
        file.truncate(max(size, len(first) + 1))
    descriptor = os.open(path, os.O_WRONLY | os.O_APPEND)
    if deleted:
        os.unlink(path)
    return descriptor


def spawn(path, arguments, environment, descriptors=()):
    pid = os.fork()
    if pid:
        return pid
    try:
        os.setsid()
        os.chdir("/")
        null = os.open("/dev/null", os.O_RDWR)
        sources = [fcntl.fcntl(fd, fcntl.F_DUPFD, 200) for fd in (null, null, null, *descriptors)]
        for target, fd in enumerate(sources):
            os.dup2(fd, target)
        os.closerange(len(sources), 1024)
        signal.signal(signal.SIGTERM, signal.SIG_DFL)
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)
        os.setgroups([USERS])
        os.setgid(USERS)
        os.setuid(GUEST)
        os.execve(path, arguments, environment)
    finally:
        os._exit(127)


def ended():
    """Returns the processes that have ended since the last call."""
    pids = []
    while True:
        try:
            pid, _ = os.waitpid(-1, os.WNOHANG)
        except ChildProcessError:
            return pids
        if not pid:
            return pids
        pids.append(pid)


def send(function, pid, number):
    """Sends a signal as guest, because root has no right to do so here."""
    os.seteuid(GUEST)
    try:
        function(pid, number)
    except ProcessLookupError:
        pass
    os.seteuid(0)


def main():
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    os.umask(0o022)
    with open("/run/handover/plan.json") as file:
        plan = json.load(file)
    commands = []
    for process in plan:
        descriptors = [open_file(**file) for file in process["files"]]
        descriptors += [listen(process["port"])] if process["port"] else []
        commands.append((PROGRAMS + process["program"], process["arguments"], process["environment"], descriptors))
    commands += [(service[0], service, ENVIRONMENT) for service in SERVICES]

    running = {}
    while True:
        for command in commands:
            if command not in running.values():
                try:
                    running[spawn(*command)] = command
                except OSError:  # the limit for processes is reached, try again later
                    pass
        time.sleep(1)
        for pid in ended():
            if running.pop(pid, None):
                send(os.killpg, pid, signal.SIGKILL)  # workers that lost their main process
        for pid in running:
            send(os.kill, pid, signal.SIGCONT)  # wakes up processes that somebody has suspended


main()
