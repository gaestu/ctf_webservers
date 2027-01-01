# Crossroads

Contains spoilers. Status: **built**, see [challenges/23-crossroads](../../challenges/23-crossroads/).

- **Level:** hard
- **Technology:** HAProxy
- **Type:** Lab (see [shared design](../README.md#shared-design-of-the-labs))
- **challenge.conf:** `FLAGS=(FLAG)`, `SECRETS=(SEED TERMINAL_PASSWORD)`

## Story

A ticket shop has three application servers. Since the last change, one in nine orders fails.

## Learning goal

Read the detailed HAProxy log: timers, queues and termination states.

## Setup

`report` and `shell`. Evidence: HAProxy configuration before and after the change, and the HTTP log of two days.

## Questions

1. Which backend server causes the errors?
2. Who ended the failed connections, and in which phase?
3. Which health check setting hides the problem?
4. How long did requests wait in the queue at the worst moment?

`report` shows the flag once all answers are correct.

## Intended path

Split the log into its fields, group by server and termination state, compare the timers, then compare the two configurations.

## Notes for building

Keep the log consistent with the HAProxy documentation for `option httplog`, especially the order of the timers and the four-character termination state.
