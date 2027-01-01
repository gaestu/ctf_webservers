# Two Houses

Contains spoilers. Status: **built**, see [challenges/06-two-houses](../../challenges/06-two-houses/).

- **Level:** easy
- **Technology:** nginx and Apache configuration
- **Type:** Lab (see [shared design](../README.md#shared-design-of-the-labs))
- **challenge.conf:** `FLAGS=(FLAG)`, `SECRETS=(SEED TERMINAL_PASSWORD)`

## Story

Two neighbouring guest houses share an administrator. One site runs on nginx, the other on Apache, and nobody remembers what is configured where.

## Learning goal

Find your way around both configuration layouts and predict which file a request ends up at.

## Setup

`report`, `shell`, `nginx` and `apache`. Both servers run on the internal network, and their configuration is mounted read-only in `shell`.

## Questions

1. Which site answers on nginx if the host name is unknown?
2. Which directory does a given URL on nginx come from?
3. Which Apache virtual host still points to an old document root?
4. Which Apache module is missing, so that one of the configured rules has no effect?

`report` shows the flag once all answers are correct.

## Intended path

Follow the include directives, list server blocks and virtual hosts, apply the nginx location order, then confirm each answer with `curl -H 'Host: ...'`.

## Notes for building

Generate host names and paths from the seed. Use an `<IfModule>` block for the last question, so that Apache starts without an error.
