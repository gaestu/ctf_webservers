# Night Shift

Contains spoilers. Status: **built**, see [challenges/05-night-shift](../../challenges/05-night-shift/).

- **Level:** easy
- **Technology:** nginx logs
- **Type:** Lab (see [shared design](../README.md#shared-design-of-the-labs))
- **challenge.conf:** `FLAGS=(FLAG)`, `SECRETS=(SEED TERMINAL_PASSWORD)`

## Story

A small hotel finds its booking page defaced in the morning. The night porter saved the web server logs.

## Learning goal

Read the nginx access and error log, filter by client, status and time, and put events in order.

## Setup

`report` and `shell`. Evidence: `access.log` (about 17,000 lines, combined format) and `error.log` of one night.

## Questions

1. Which client address scanned the site?
2. How many different user names that do not exist did it try?
3. When did it receive its first reply with status 200 from a page below `/admin/`?
4. Which user agent did it send after the scan?
5. How many bytes did the server send to this client in total?

`report` shows the flag once all answers are correct.

## Intended path

Count requests per client, look at the share of 404 replies, follow that one client through the night, then sum up the size column.

## Notes for building

Add a harmless search engine and a monitoring service with more requests than the intruder, so that the top client is not the answer.
