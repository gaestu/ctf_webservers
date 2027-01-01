# Signal Box

Contains spoilers. Status: **built**, see [challenges/33-signal-box](../../challenges/33-signal-box/).

- **Level:** expert
- **Technology:** Behaviour of reverse proxies and caches
- **Type:** `web` only, a page and a JSON API, no terminal
- **challenge.conf:** `FLAGS=(FLAG)`, `SECRETS=(SEED)`

## Story

An old signal box directs requests to four tracks. The plans are lost, and the railway only allows a few test trains.

## Learning goal

Work out an unknown configuration with few, well-planned experiments.

## Setup

A participant starts a session and gets a token and a random, private set of rules. With the token, they may send 60 test requests. A test request is a description in JSON (method, host, path, query, headers, virtual time), not a real HTTP request. The reply names the track and states whether the answer came from the cache.

The rules combine the behaviour of real proxies, with different values in every session:

- path rules with exact, prefix and regular expression matches, in the order of precedence nginx uses
- upper and lower case, double slashes, dot segments and percent encoding in paths
- a header or a cookie that overrides the path, but only for certain hosts or methods
- a cache whose key contains only part of the query, with a lifetime in virtual time
- a stable, weighted distribution by one field for a part of the requests

The page explains the API and the format of the requests, and which kinds of rules exist, but not their values or order.

## Goal

At the end, the participant gets 16 new requests, which depend on each other through the cache, and predicts all 16 replies in one submission. There is one submission per session. The flag appears if all are correct.

## Intended path

Plan experiments that change one thing at a time, keep a table of the results, build a model of the rules in code, check it against all replies and only then ask for the 16 requests.

## Notes for building

- The 16 requests only appear after the participant ends the test phase. After that, no more test requests are possible.
- The rules must be determinable with the budget. Write a solver that only uses the public API, and show that it solves at least 95 of 100 random sessions with at most 60 requests.
- Random guessing must fail: all four tracks and both cache states have to occur among the 16 requests, and at least ten of them depend on a rule other than the plain path rule.
- Sessions are independent, kept in memory, limited in number per address and removed after two hours. Derive the rules from `SEED` and a random session token, so a token says nothing about the rules.
- Show the number of test requests used next to the flag. This allows comparing people and agents.
