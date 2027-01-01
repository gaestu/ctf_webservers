# Chain of Custody

Contains spoilers. Status: **built**, see [challenges/09-chain-of-custody](../../challenges/09-chain-of-custody/).

- **Level:** hard
- **Technology:** nginx, application and PostgreSQL logs
- **Type:** Lab (see [shared design](../README.md#shared-design-of-the-labs))
- **challenge.conf:** `FLAGS=(FLAG)`, `SECRETS=(SEED TERMINAL_PASSWORD)`

## Story

An auction house sees a bid that nobody admits to. Three systems recorded parts of the truth.

## Learning goal

Follow one request through proxy, application and database, although each system logs something different.

## Setup

`report` and `shell`. Evidence: nginx access log with request ID, application log as JSON lines, PostgreSQL log with process ID and transaction.

## Questions

1. Which request ID belongs to the disputed bid?
2. Which account was signed in, and from which client address?
3. Which database process wrote the bid?
4. Which second change did the same transaction make?

`report` shows the flag once all answers are correct.

## Intended path

Start with the bid in the database log, move to the application log by time and connection, take the request ID there and look it up in the proxy log.

## Notes for building

The application clock is a fixed number of seconds off. Participants can find the offset with requests that appear only once. Include several bids in the same second.
