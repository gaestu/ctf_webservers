# Slow Kitchen

Contains spoilers. Status: **built**, see [challenges/15-slow-kitchen](../../challenges/15-slow-kitchen/).

- **Level:** medium
- **Technology:** MariaDB performance
- **Type:** Lab (see [shared design](../README.md#shared-design-of-the-labs))
- **challenge.conf:** `FLAGS=(FLAG)`, `SECRETS=(SEED TERMINAL_PASSWORD)`

## Story

A restaurant's ordering system is fast at noon and unusable in the evening. The database is suspected.

## Learning goal

Evaluate the slow query log and use EXPLAIN to see why an index is missing or not used.

## Setup

`report`, `shell` and `mariadb`. Evidence: a slow query log of one evening and read-only access to the same database.

## Questions

1. Which kind of query used the most time in total?
2. Which table is read completely for it?
3. Which existing index cannot be used by the second query, and because of which function?
4. At what time did the load start?

`report` shows the flag once all answers are correct.

## Intended path

Group the log by query pattern instead of looking at the slowest single entry, then run EXPLAIN for the candidates.

## Notes for building

The slowest single query is a harmless nightly report. Set a statement timeout and a connection limit per account. About 50,000 rows are enough.
