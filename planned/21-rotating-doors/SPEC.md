# Rotating Doors

Contains spoilers. Status: **built**, see [challenges/21-rotating-doors](../../challenges/21-rotating-doors/).

- **Level:** hard
- **Technology:** Log formats and rotation
- **Type:** Lab (see [shared design](../README.md#shared-design-of-the-labs))
- **challenge.conf:** `FLAGS=(FLAG)`, `SECRETS=(SEED TERMINAL_PASSWORD)`

## Story

A department store closes, and its archive holds the logs of four web servers from three countries.

## Learning goal

Merge logs with different formats, time zones and rotation into one reliable timeline.

## Setup

`report` and `shell`. Evidence: nginx (combined), Apache (own `LogFormat`), Caddy (JSON) and HAProxy, partly compressed and rotated.

## Questions

1. In which order did a given client visit the four servers?
2. How much time passed between its first and last request?
3. For which period are logs of one server missing?
4. Which server wrote local time during the change to summer time?

`report` shows the flag once all answers are correct.

## Intended path

Work out every format from the configuration, convert all times to UTC, then merge, sort and look for gaps.

## Notes for building

`shell` needs `jq`, `zcat` and Python. Include the hour that is skipped when the clocks change.
