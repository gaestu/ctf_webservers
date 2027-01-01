# Torn Pages

Contains spoilers. Status: **built**, see [challenges/32-torn-pages](../../challenges/32-torn-pages/).

- **Level:** expert
- **Technology:** PostgreSQL storage format
- **Type:** Lab (see [shared design](../README.md#shared-design-of-the-labs))
- **challenge.conf:** `FLAGS=(FLAG)`, `SECRETS=(SEED TERMINAL_PASSWORD)`

## Story

The database server of a town archive burned down. Only some files of the data directory survived, and no PostgreSQL will start with them.

## Learning goal

Understand how PostgreSQL stores rows: pages, row versions, transaction status, compressed and outsourced values.

## Setup

`report`, `shell` and `archive`. `archive` is a PostgreSQL 17 server that fills a database from the seed at startup, shuts down cleanly and copies selected files to the evidence volume. It is not reachable from `shell`.

Evidence: the files of `pg_class`, `pg_attribute`, `pg_type` and the user tables with their TOAST tables, `pg_filenode.map`, `pg_xact`, and nothing else. File names stay as they are. `shell` has Python, `xxd` and `file`, but no PostgreSQL programs.

## Questions

1. What is the name of the table that holds the file with a given number?
2. Which value did a given record have before its last committed change?
3. Which amount was written by a transaction that was rolled back?
4. What is the SHA-256 of a long document that is stored compressed and in several parts?
5. How many rows of a given table were visible when the server stopped?

`report` shows the flag once all answers are correct.

## Intended path

Read the page layout, find the catalog files with `pg_filenode.map`, connect files with tables and columns, decode row versions, check `xmin` and `xmax` against `pg_xact`, put the TOAST parts together and decompress them.

## Notes for building

- Turn autovacuum off and avoid page pruning, so that old row versions survive. Verify this for each start, and repeat the preparation if a version is missing.
- Hint bits must not give away the transaction status everywhere. Leave the decisive rows without hint bits, so that `pg_xact` is needed.
- Use `pglz`, the PostgreSQL default, for the long document. Include columns with NULL, alignment gaps and short and long text headers.
- Drop one column and add another, so that guessing the columns from the data leads to wrong results.
- The answers come from the seed. File numbers may differ per start, so the page has to show the number from the current evidence.
