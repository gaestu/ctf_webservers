# Rewind

Contains spoilers. Status: **built**, see [challenges/16-rewind](../../challenges/16-rewind/).

- **Level:** hard
- **Technology:** PostgreSQL logs and backups
- **Type:** Lab (see [shared design](../README.md#shared-design-of-the-labs))
- **challenge.conf:** `FLAGS=(FLAG)`, `SECRETS=(SEED TERMINAL_PASSWORD)`

## Story

A savings club misses money. There is a backup from midnight and a statement log, but the table itself was changed afterwards.

## Learning goal

Reconstruct an earlier state from a dump and a log, and take transactions into account.

## Setup

`report`, `shell` and `postgres`. Evidence: a plain SQL dump, the statement log of the day and read-only access to the current state.

## Questions

1. What was the balance of a given account at a given time?
2. Which change was rolled back and must not be counted?
3. Which session made the change that is missing from the official journal?
4. By how much do the current state and the reconstructed state differ?

`report` shows the flag once all answers are correct.

## Intended path

Load the numbers from the dump, separate the log by process ID, drop rolled-back transactions, and apply the rest up to the given time.

## Notes for building

Interleave at least four sessions. One transaction starts before the given time and commits after it. Keep the number of relevant changes small enough for `awk` or a short script.
