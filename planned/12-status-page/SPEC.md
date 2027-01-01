# Status Page

Contains spoilers. Status: **built**, see [challenges/12-status-page](../../challenges/12-status-page/).

- **Level:** easy
- **Technology:** HTTP
- **Type:** `web`, described below
- **challenge.conf:** `FLAGS=(FLAG)`, `SECRETS=(SEED)`

## Story

A lighthouse keeper publishes the state of the lamp in an old-fashioned way: you have to ask politely and correctly.

## Learning goal

Use HTTP by hand: redirects, headers, methods, content negotiation, ranges and conditional requests.

## Setup

Only `web`, no shell. Five stations, each explains its task in plain words and returns a code for the next one.

## Stations

1. Station 1: read a header of a redirect that browsers skip.
2. Station 2: find the allowed methods and use the right one.
3. Station 3: ask for the same page in another format.
4. Station 4: fetch only a part of a large file.
5. Station 5: send a conditional request that the server answers with 304.

The last station returns the flag.

## Intended path

Work through the stations with `curl -v`, and change one part of the request at a time. The last station returns the flag.

## Notes for building

Derive all codes from the seed, so the server needs no state. Use Flask and check that Gunicorn and the gateway pass the headers on unchanged.
