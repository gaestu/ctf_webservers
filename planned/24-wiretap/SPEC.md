# Wiretap

Contains spoilers. Status: **built**, see [challenges/24-wiretap](../../challenges/24-wiretap/).

- **Level:** hard
- **Technology:** Packet capture of web and database
- **Type:** Lab (see [shared design](../README.md#shared-design-of-the-labs))
- **challenge.conf:** `FLAGS=(FLAG)`, `SECRETS=(SEED TERMINAL_PASSWORD)`

## Story

A weather service delivers wrong values once a day. The network team recorded ten minutes of traffic.

## Learning goal

Evaluate a packet capture and connect an HTTP request with the database query it triggers.

## Setup

`report` and `shell`. Evidence: one capture file with HTTP and unencrypted PostgreSQL traffic between three hosts. `shell` contains `tshark`.

## Questions

1. Which HTTP request returned the wrong value?
2. Which database query belongs to it?
3. Which value did the database return, and what did the application turn it into?
4. Which connection was reset, and by which side?

`report` shows the flag once all answers are correct.

## Intended path

Get an overview of the conversations, follow the HTTP stream, then look for the database stream in the same period and read query and result.

## Notes for building

Build the capture at startup, for example with Scapy. Reading a file needs no additional capabilities. Keep it below 20 MB.
