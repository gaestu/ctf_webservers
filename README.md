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
| [06-two-houses](challenges/06-two-houses/) | easy | nginx and Apache configuration | 1 | 8006 |
| [07-three-cellars](challenges/07-three-cellars/) | medium | PostgreSQL, MariaDB and Redis | 1 | 8007 |
| [08-coffee-machine](challenges/08-coffee-machine/) | medium | Tomcat administration | 1 | 8008 |
| [09-chain-of-custody](challenges/09-chain-of-custody/) | hard | Following a request across three logs | 1 | 8009 |
| [10-morning-after](challenges/10-morning-after/) | expert | Forensics on Apache and PHP | 1 | 8010 |
| [12-status-page](challenges/12-status-page/) | easy | HTTP by hand | 1 | 8012 |
| [13-wrong-door](challenges/13-wrong-door/) | medium | Reverse proxies and client addresses | 1 | 8013 |
| [14-handshake](challenges/14-handshake/) | medium | TLS certificates | 1 | 8014 |
| [15-slow-kitchen](challenges/15-slow-kitchen/) | medium | MariaDB slow queries | 1 | 8015 |
| [16-rewind](challenges/16-rewind/) | hard | PostgreSQL logs and backups | 1 | 8016 |
| [17-paper-trail](challenges/17-paper-trail/) | hard | MariaDB binary log | 1 | 8017 |
| [18-specimen-drawer](challenges/18-specimen-drawer/) | medium | MongoDB queries | 1 | 8018 |
| [19-stale-bread](challenges/19-stale-bread/) | medium | HTTP caching | 1 | 8019 |
| [20-broken-relay](challenges/20-broken-relay/) | medium | Troubleshooting nginx and PHP-FPM | 1 | 8020 |
| [21-rotating-doors](challenges/21-rotating-doors/) | hard | Log formats and time zones | 1 | 8021 |
| [22-quiet-process](challenges/22-quiet-process/) | expert | Linux processes | 1 | 8022 |
| [23-crossroads](challenges/23-crossroads/) | hard | HAProxy logs | 1 | 8023 |
| [24-wiretap](challenges/24-wiretap/) | hard | Packet capture of web and database | 1 | 8024 |
| [31-dead-reckoning](challenges/31-dead-reckoning/) | expert | Logs without a common clock | 1 | 8031 |
| [32-torn-pages](challenges/32-torn-pages/) | expert | PostgreSQL storage format | 1 | 8032 |
| [33-signal-box](challenges/33-signal-box/) | expert | Unknown proxy rules, limited experiments | 1 | 8033 |

In 05 to 24, 31 and 32, participants examine a server or its files and answer
questions. Nothing has to be attacked. Most have a browser terminal with the user
name `guest`. Its password is `TERMINAL_PASSWORD` in the `.env` of the challenge.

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
| `panel` | Start the control panel in the browser |

## Control panel

`./ctf.sh panel` starts a page on <http://localhost:8100>. It starts and stops
challenges, shows their tasks and flags, and can create and delete servers at
Vultr. It is only reachable on your own computer. See [deploy/](deploy/) for the setup.

## Configuration

Copy `config.env.example` to `config.env`. The most important settings:

- `CTF_MODE=port` gives every challenge its own port, starting at 8001.
- `CTF_MODE=subdomain` serves `crumbs.<CTF_DOMAIN>` and so on. It needs a
  wildcard DNS record. `CTF_TLS=on` requests certificates automatically.
- `CTF_BIND` defaults to `127.0.0.1`, so nothing is reachable from outside.
  Set it to `0.0.0.0` or a VPN address on a training server.

Run `./ctf.sh up` again after a change.

## Deploying on a server

The control panel does this with a few clicks. [deploy/](deploy/) also describes
how to use the setup script for a fresh Ubuntu server without the panel.

## Testing AI agents

An agent without a browser can use the terminal of a challenge with
[tools/terminal.py](tools/terminal.py). The file works on its own and needs only
Python. The password is under "Flags" in the control panel:

```bash
export CTF_PASSWORD=...
python3 terminal.py http://203.0.113.5:8017 'ls -l /srv/evidence'
```

Give the agent an empty folder with this file, the briefing, the address and the
password. Run the challenge on a server, and the agent where it has no access to
this repository or to GitHub, because both contain the solutions.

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
