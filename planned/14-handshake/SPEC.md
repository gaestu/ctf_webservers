# Handshake

Contains spoilers. Status: **built**, see [challenges/14-handshake](../../challenges/14-handshake/).

- **Level:** medium
- **Technology:** TLS certificates
- **Type:** Lab (see [shared design](../README.md#shared-design-of-the-labs))
- **challenge.conf:** `FLAGS=(FLAG)`, `SECRETS=(SEED TERMINAL_PASSWORD)`

## Story

A post office has moved six services to new certificates. Four of them cause complaints.

## Learning goal

Read certificates and chains, and tell the typical errors apart.

## Setup

`report`, `shell` and `tls`. `tls` is an nginx server with six host names on the internal network. The root certificate is available in `shell`.

## Questions

1. Which service has an expired certificate?
2. Which one has a certificate for a different name?
3. Which one does not send the intermediate certificate?
4. Which one uses a certificate from an unknown authority?
5. What is the serial number of the certificate that is valid the longest?

`report` shows the flag once all answers are correct.

## Intended path

Connect to every name with `openssl s_client -servername`, read dates, names and issuer, and verify against the given root.

## Notes for building

Create the authority and certificates at startup, because validity depends on the current date. Use names below `.example`.
