# Paper Trail

Contains spoilers. Status: **built**, see [challenges/17-paper-trail](../../challenges/17-paper-trail/).

- **Level:** hard
- **Technology:** MariaDB binary log
- **Type:** Lab (see [shared design](../README.md#shared-design-of-the-labs))
- **challenge.conf:** `FLAGS=(FLAG)`, `SECRETS=(SEED TERMINAL_PASSWORD)`

## Story

A museum's inventory lists a painting under a different owner than last week. The application log is empty.

## Learning goal

Read a row-based binary log and find out who changed what, and in which order.

## Setup

`report` and `shell`. Evidence: two binary log files and the table structure. `shell` contains `mariadb-binlog`.

## Questions

1. What was the previous owner of the painting?
2. At what time was the row changed?
3. Which other rows did the same transaction change?
4. Which value did the row have for a few seconds in between?

`report` shows the flag once all answers are correct.

## Intended path

Decode the files with `mariadb-binlog --base64-output=DECODE-ROWS -vv`, match column numbers to the table structure, and follow the row across both files.

## Notes for building

Create the log at startup with a temporary MariaDB server and generated SQL. `SET timestamp` gives the events their intended time. The relevant transaction should be close to the file change.
