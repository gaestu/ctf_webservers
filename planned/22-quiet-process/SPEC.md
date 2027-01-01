# Quiet Process

Contains spoilers. Status: **built**, see [challenges/22-quiet-process](../../challenges/22-quiet-process/).

- **Level:** expert
- **Technology:** Linux processes on a web server
- **Type:** Lab (see [shared design](../README.md#shared-design-of-the-labs))
- **challenge.conf:** `FLAGS=(FLAG)`, `SECRETS=(SEED TERMINAL_PASSWORD)`

## Story

The disk of a news site is full, but nobody can find the large file. A colleague says that something else is running there too.

## Learning goal

Examine a running system with `/proc`: processes, open files, sockets, environment and scheduled jobs.

## Setup

`report` and `shell`. Here, `shell` also runs nginx and a few small helper processes under the same user as the terminal.

## Questions

1. Which process keeps a deleted file open?
2. What does the first line of this deleted file say?
3. Which process shows a name that does not match its program?
4. Which local port does it listen on, and what started it?

`report` shows the flag once all answers are correct.

## Intended path

Go through `/proc/<pid>/fd`, `exe`, `cmdline`, `environ` and `status`, and match the sockets in `/proc/net/tcp` with the open files.

## Notes for building

The helpers only sleep and answer with fixed text. Participants can stop them, so a small supervisor has to restart each one in the same state. The tools `lsof` and `ss` are left out on purpose. The terminal password and the flag must not be visible in any process.
