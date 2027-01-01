# Wrong Door

Contains spoilers. Status: **built**, see [challenges/13-wrong-door](../../challenges/13-wrong-door/).

- **Level:** medium
- **Technology:** Reverse proxies and client addresses
- **Type:** Lab (see [shared design](../README.md#shared-design-of-the-labs))
- **challenge.conf:** `FLAGS=(FLAG)`, `SECRETS=(SEED TERMINAL_PASSWORD)`

## Story

An online pharmacy blocked the wrong customer, because the logs show an address that is not the real one.

## Learning goal

Understand how proxies pass on the client address, and which part of the header can be trusted.

## Setup

`report` and `shell`. Evidence: configuration and logs of an outer proxy, an inner proxy and the application.

## Questions

1. Which address did the outer proxy really talk to for the blocked order?
2. Which requests carried a forwarded address that the client made up?
3. Which setting makes the inner proxy trust too much?
4. How many orders are assigned to the wrong client because of it?

`report` shows the flag once all answers are correct.

## Intended path

Compare the connection address in the outer log with the forwarded header in the inner one, then read the real-IP settings.

## Notes for building

Use addresses from the documentation ranges (192.0.2.0/24, 198.51.100.0/24, 203.0.113.0/24) and private ranges for the proxies.
