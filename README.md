# CTF Webservers

Self-made web security challenges for training courses. Every challenge lives in
its own folder and runs in Docker, locally or on a training server.

> **Spoilers.** This repository contains the source code of the challenges and
> the location of every flag. If you want to solve them, only read the
> `BRIEFING.md` of a challenge. The flag values are generated on each server and
> are not in the repository.

## Challenges

| Folder | Level | Topics | Flags | Port |
| --- | --- | --- | --- | --- |
| [01-crumbs](challenges/01-crumbs/) | easy | Web basics | 1 | 8001 |
| [02-card-catalogue](challenges/02-card-catalogue/) | medium | Injection, flag in a database | 1 | 8002 |
| [03-northpost](challenges/03-northpost/) | hard | Access control and application logic | 1 | 8003 |
| [04-inkwell](challenges/04-inkwell/) | expert | Server and privilege escalation | 2 | 8004 |
| [05-night-shift](challenges/05-night-shift/) | easy | Web server logs | 1 | 8005 |

**Known issue:** 04-inkwell builds, but its container does not start yet.

## Quick start

Requires Linux, Bash and a recent Docker with the Compose plugin
(developed with Docker 29).

```bash
./ctf.sh up          # all challenges
./ctf.sh up 01 03    # selected challenges
./ctf.sh status      # levels, state and URLs
./ctf.sh flags       # current flags
```

`challenges/<name>/deploy.sh` does the same for a single challenge.

| Command | Effect |
| --- | --- |
| `up` | Build and start, generate flags on first use |
| `down` | Stop and remove, keep the flags |
| `reset` | Recreate from a clean state, keep the flags |
| `rotate` | New flags and secrets, then recreate |
| `status`, `flags`, `logs` | Show information |
| `new` | Create an empty challenge from a template |
| `check` | Verify the rules for challenges |

## Configuration

Copy `config.env.example` to `config.env`. The most important settings:

- `CTF_MODE=port` gives every challenge its own port, starting at 8001.
- `CTF_MODE=subdomain` serves `crumbs.<CTF_DOMAIN>` and so on. It needs a
  wildcard DNS record. `CTF_TLS=on` requests certificates automatically.
- `CTF_BIND` defaults to `127.0.0.1`, so nothing is reachable from outside.
  Set it to `0.0.0.0` or a VPN address on a training server.

Run `./ctf.sh up` again after a change.

## Deploying on a server

[deploy/](deploy/) contains a setup script for a fresh Ubuntu server, for example
on Vultr, and the steps to use it.

## Flags

Flags look like `CTF{<challenge>_<16 hex digits>}`. They are random, created on
the first deployment and stored in `challenges/<name>/.env`, which Git ignores.
Use `rotate` before each course to get new ones.

## Running it safely

The applications are vulnerable on purpose.

- Use a dedicated VM without other services or data, ideally behind a VPN.
- Only the gateway publishes ports. Each challenge has its own internal Docker
  network, intended to block access to the internet and other challenges.
- Containers share the kernel of the server. Keep the server and Docker updated.
- All participants share one instance. Use `reset` if something breaks.

## Adding a challenge

```bash
./ctf.sh new 05-my-name medium   # creates a runnable, empty challenge
./ctf.sh check 05                # verifies the rules for files and containers
```

[CONTRIBUTING.md](CONTRIBUTING.md) explains the rules and how to work with AI
models. `check` needs Python 3.9 or newer.
