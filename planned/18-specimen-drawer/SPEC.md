# Specimen Drawer

Contains spoilers. Status: **built**, see [challenges/18-specimen-drawer](../../challenges/18-specimen-drawer/).

- **Level:** medium
- **Technology:** MongoDB
- **Type:** Lab (see [shared design](../README.md#shared-design-of-the-labs))
- **challenge.conf:** `FLAGS=(FLAG)`, `SECRETS=(SEED TERMINAL_PASSWORD)`

## Story

A natural history collection was digitised by volunteers. Every one of them had their own idea of the format.

## Learning goal

Query documents without a fixed structure: nested fields, arrays, different types and aggregation.

## Setup

`report`, `shell` and `mongodb`. `shell` contains `mongosh` and a read-only account.

## Questions

1. How many beetles were collected by a given person, counting every way of writing the year?
2. Which field exists in only one document?
3. Which drawer holds the most different species?
4. Which document refers to a specimen that does not exist?

`report` shows the flag once all answers are correct.

## Intended path

Look at samples and field types first, then build an aggregation with `$unwind`, `$group` and `$lookup`.

## Notes for building

MongoDB 5 and newer need a CPU with AVX, so check the target server. Limit run time and memory of the service.
