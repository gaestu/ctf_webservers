# Three Cellars

Contains spoilers. Status: **built**, see [challenges/07-three-cellars](../../challenges/07-three-cellars/).

- **Level:** medium
- **Technology:** PostgreSQL, MariaDB, Redis
- **Type:** Lab (see [shared design](../README.md#shared-design-of-the-labs))
- **challenge.conf:** `FLAGS=(FLAG)`, `SECRETS=(SEED TERMINAL_PASSWORD)`

## Story

A wine merchant has grown through acquisitions. Every cellar keeps its stock in a different database.

## Learning goal

Connect with the right client, explore an unknown structure and compare how the three systems handle types, schemas and rights.

## Setup

`report`, `shell`, `postgres`, `mariadb` and `redis`. `shell` has all three clients and prepared read-only accounts.

## Questions

1. Which bottle is in stock in all three cellars?
2. Which PostgreSQL schema is not on the search path, and what does its table contain?
3. Which MariaDB table may the account see but not read?
4. Which Redis key expires, and what type does it have?

`report` shows the flag once all answers are correct.

## Intended path

List databases, schemas and tables, read the grants, scan the Redis keys by type, then join the three stock lists by hand.

## Notes for building

Limit the Redis account with ACLs to read commands. Renew the expiring key regularly, because the instance runs for days. Set a statement timeout in both SQL databases.
