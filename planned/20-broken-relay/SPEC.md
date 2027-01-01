# Broken Relay

Contains spoilers. Status: **built**, see [challenges/20-broken-relay](../../challenges/20-broken-relay/).

- **Level:** medium
- **Technology:** Troubleshooting nginx and PHP-FPM
- **Type:** Lab (see [shared design](../README.md#shared-design-of-the-labs))
- **challenge.conf:** `FLAGS=(FLAG)`, `SECRETS=(SEED TERMINAL_PASSWORD)`

## Story

A radio station's website shows five different errors on one day. The administrator restarted everything five times.

## Learning goal

Get from an error page to its cause: 403, 413, 502, 503 and 504.

## Setup

`report` and `shell`. Evidence: nginx and PHP-FPM configuration, error logs, and a listing with owners and permissions.

## Questions

1. Which setting caused the 413 errors?
2. Which path of the socket is wrong in one of the two configurations?
3. Which limit was reached before the 503 errors?
4. Which script ran longer than the proxy waits?
5. Which directory causes the 403 error?

`report` shows the flag once all answers are correct.

## Intended path

Match each status code in the access log with the error log entry of the same second, then find the matching setting.

## Notes for building

Every error has exactly one cause. Add a few harmless warnings, as they appear on any server.
