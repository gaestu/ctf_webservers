# Stale Bread

Contains spoilers. Status: **built**, see [challenges/19-stale-bread](../../challenges/19-stale-bread/).

- **Level:** medium
- **Technology:** HTTP caching with nginx
- **Type:** Lab (see [shared design](../README.md#shared-design-of-the-labs))
- **challenge.conf:** `FLAGS=(FLAG)`, `SECRETS=(SEED TERMINAL_PASSWORD)`

## Story

A bakery changes its prices every morning, but some customers still see yesterday's.

## Learning goal

Understand cache headers, cache keys and lifetimes, and recognise a wrong cache configuration.

## Setup

`report`, `shell`, `cache` (nginx) and `origin`. Configuration and a log with the cache status are readable in `shell`.

## Questions

1. Which path is kept longer than the origin allows?
2. Which part of the URL is missing from the cache key?
3. Which two customers therefore got the same page?
4. For how many seconds was the old price visible?

`report` shows the flag once all answers are correct.

## Intended path

Compare the headers of origin and cache, read the `proxy_cache` settings, and prove the effect in the log.

## Notes for building

Answer all questions from configuration and recorded logs, not from the live cache, because all participants share it. The pages contain no personal data.
