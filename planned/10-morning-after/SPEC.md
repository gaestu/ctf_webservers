# Morning After

Contains spoilers. Status: **built**, see [challenges/10-morning-after](../../challenges/10-morning-after/).

- **Level:** expert
- **Technology:** Forensics on Apache and PHP
- **Type:** Lab (see [shared design](../README.md#shared-design-of-the-labs))
- **challenge.conf:** `FLAGS=(FLAG)`, `SECRETS=(SEED TERMINAL_PASSWORD)`

## Story

A theatre's web server was taken off the network after strange mails were sent. You get a copy of the system.

## Learning goal

Examine a compromised server methodically: timeline, changed files, persistence and the first point of entry.

## Setup

`report` and `shell`. Evidence: a read-only directory tree of the server (`/etc`, `/var/www`, `/var/log`, `/var/spool/cron`, `/home`) plus a file list with hashes from before the incident.

## Questions

1. Which file was the first one the intruder placed, and when?
2. Which original file was changed, although its modification time looks untouched?
3. How does the intruder come back after a restart?
4. Which account was used, and from which address did it first sign in?
5. Which request in the access log fits the first file?

`report` shows the flag once all answers are correct.

## Intended path

Compare hashes with the old list, build a timeline from logs and file times, check cron, service and SSH key files, then work backwards to the first request.

## Notes for building

All traces are inert. Placed files contain a comment or harmless text instead of working code, and nothing in the evidence is ever executed. Store file times in a listing if they do not survive the volume.
