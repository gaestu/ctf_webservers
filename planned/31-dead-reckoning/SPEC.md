# Dead Reckoning

Contains spoilers. Status: **built**, see [challenges/31-dead-reckoning](../../challenges/31-dead-reckoning/).

- **Level:** expert
- **Technology:** Logs of distributed web services
- **Type:** Lab (see [shared design](../README.md#shared-design-of-the-labs))
- **challenge.conf:** `FLAGS=(FLAG)`, `SECRETS=(SEED TERMINAL_PASSWORD)`

## Story

A shipping company runs seven small services in seven ports. One container was released twice, and every port swears that its clock is right.

## Learning goal

Order events by cause and effect when no clock can be trusted.

## Setup

`report` and `shell` with Python and `jq`. Evidence: one log per service, each in its own realistic format (nginx, Apache, JSON lines, logfmt, syslog, PostgreSQL, HAProxy), and a short `services.txt` that says which service calls which.

- Every clock has its own offset and drift. Two clocks also jump once, when they are corrected. No log says so directly.
- Calls between services appear in the logs of both sides. Only some hops pass on the request ID. The others have to be matched by size, path and order.
- Calls are retried after timeouts, so the same call can appear twice at the receiver, but only once as successful at the sender.
- `services.txt` states the one fact about time that holds: the clock of one named service is the reference.

## Questions

1. Which container was released twice?
2. Which service started the second release?
3. At what time of the reference clock did the second release reach the database, to the nearest ten seconds?
4. Which service's clock jumped first, and by how many seconds (rounded to ten)?
5. In which order did the seven services first handle the second release?

`report` shows the flag once all answers are correct.

## Intended path

Match calls on both sides, use request and reply as lower and upper bounds for the offset, fit offset and drift per service in sections, find the jumps as breaks in the fit, then convert everything to the reference clock.

## Notes for building

- Every answer must follow from the evidence with a clear margin. The generator has to verify this for each seed: calculate the bounds from the logs, and add more calls if an answer is not unique.
- Sorting by the written times has to give a plausible but wrong answer to questions 2, 3 and 5.
- Several other containers look as if they were released twice, but are retries of the same release.
- About 60,000 lines in total, so that reading alone does not help.
