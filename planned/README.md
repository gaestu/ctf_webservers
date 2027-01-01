# Planned challenges

> **Spoilers.** The specifications contain questions and solutions. Do not
> publish this folder if participants or applicants can find the repository.

Each folder contains the `SPEC.md` of one challenge. The
folders are not in `challenges/`, because `ctf.sh` treats every numbered folder
there as a finished challenge.

| Specification | Level | Technology | Status |
| --- | --- | --- | --- |
| [05-night-shift](05-night-shift/SPEC.md) | easy | nginx logs | built |
| [06-two-houses](06-two-houses/SPEC.md) | easy | nginx and Apache configuration | built |
| [07-three-cellars](07-three-cellars/SPEC.md) | medium | PostgreSQL, MariaDB, Redis | built |
| [08-coffee-machine](08-coffee-machine/SPEC.md) | medium | Apache Tomcat | built |
| [09-chain-of-custody](09-chain-of-custody/SPEC.md) | hard | nginx, application and PostgreSQL logs | built |
| [10-morning-after](10-morning-after/SPEC.md) | expert | Forensics on Apache and PHP | built |
| [11-lost-and-found](11-lost-and-found/SPEC.md) | easy | Web API and browser | incomplete |
| [12-status-page](12-status-page/SPEC.md) | easy | HTTP | built |
| [13-wrong-door](13-wrong-door/SPEC.md) | medium | Reverse proxies and client addresses | built |
| [14-handshake](14-handshake/SPEC.md) | medium | TLS certificates | built |
| [15-slow-kitchen](15-slow-kitchen/SPEC.md) | medium | MariaDB performance | built |
| [16-rewind](16-rewind/SPEC.md) | hard | PostgreSQL logs and backups | built |
| [17-paper-trail](17-paper-trail/SPEC.md) | hard | MariaDB binary log | built |
| [18-specimen-drawer](18-specimen-drawer/SPEC.md) | medium | MongoDB | built |
| [19-stale-bread](19-stale-bread/SPEC.md) | medium | HTTP caching with nginx | built |
| [20-broken-relay](20-broken-relay/SPEC.md) | medium | Troubleshooting nginx and PHP-FPM | built |
| [21-rotating-doors](21-rotating-doors/SPEC.md) | hard | Log formats and rotation | built |
| [22-quiet-process](22-quiet-process/SPEC.md) | expert | Linux processes on a web server | built |
| [23-crossroads](23-crossroads/SPEC.md) | hard | HAProxy | built |
| [24-wiretap](24-wiretap/SPEC.md) | hard | Packet capture of web and database | built |
| [25-box-office](25-box-office/SPEC.md) | medium | Business logic | incomplete |
| [26-members-only](26-members-only/SPEC.md) | medium | API and data model | incomplete |
| [27-forgotten-key](27-forgotten-key/SPEC.md) | medium | Account recovery | incomplete |
| [28-guestbook](28-guestbook/SPEC.md) | hard | Browser security | incomplete |
| [29-postcard-studio](29-postcard-studio/SPEC.md) | hard | Template engines | incomplete |
| [30-patch-day](30-patch-day/SPEC.md) | expert | Secure development | incomplete |
| [31-dead-reckoning](31-dead-reckoning/SPEC.md) | expert | Logs of distributed web services | built |
| [32-torn-pages](32-torn-pages/SPEC.md) | expert | PostgreSQL storage format | built |
| [33-signal-box](33-signal-box/SPEC.md) | expert | Behaviour of reverse proxies and caches | built |

- **built**: exists in `challenges/`. Details may differ from the specification.
- **incomplete**: story, learning goal and setup are there. The author still has
  to decide on the intended path, the flag location and the hints.

## Shared design of the labs

In a lab, participants examine a server through a terminal in the browser and
answer questions. Nothing has to be attacked. All labs have these services:

| Service | Task | Networks |
| --- | --- | --- |
| `web` | Reverse proxy on port 8080: `/` leads to `report`, `/shell/` to the terminal | `edge`, `backend`, `lab` |
| `report` | Creates the evidence at startup, shows the questions, checks the answers, holds the flag | `backend` |
| `shell` | Browser terminal (`ttyd`) with an unprivileged user and the tools for the lab | `lab` |

Further servers, such as a database, only join `lab`. `backend` and `lab` are
internal networks.

### Evidence

- `report` derives all names, addresses, times and answers from `SEED`. Every
  server therefore has different answers, and `rotate` changes them.
- The same seed always gives the same evidence and the same answers.
- `report` writes the evidence to a named volume and is healthy only after that.
  `shell` waits for it and mounts the volume read-only.
- Servers that need data from the seed get it from this volume too. `SEED` is
  only passed to `report`.
- The generator and the answers are never in the image or the volume of `shell`.

### Answers

- All answers of one challenge are sent together. The page only says whether
  everything is correct, not which answer is wrong.
- Ignore upper and lower case and surrounding spaces. State the expected format
  next to each question, for example `HH:MM:SS` in UTC.
- Limit the number of attempts per minute.

### Terminal

- `web` asks for the user name `guest` and `TERMINAL_PASSWORD`. The password is
  not passed to `shell`, where participants could see it. The trainer finds it
  in the `.env` of the challenge.
- `shell` shares no network with `report`, which holds the flag.
- Everyone works as the same user. Keep the file system read-only, and keep
  `/tmp` small. Participants can read each other's files there, so say so on
  the start page.
- End idle sessions and limit their number.
- The proxy has to support WebSocket connections.

[challenges/05-night-shift](../challenges/05-night-shift/) is the reference. Copy its
three services for other labs, then replace the evidence, the questions and the
tools in `shell`. Its `test_evidence.py` shows how to test a lab.

## Building a challenge

Use one session and one branch per challenge. Prompt for the model:

```text
Read CONTRIBUTING.md, planned/README.md and planned/NN-name/SPEC.md, and
follow them. Also look at challenges/01-crumbs for the style.

Build this challenge. Start with "./ctf.sh new NN-name LEVEL". Only change files
in challenges/NN-name and add the row in README.md. For a lab, copy the
shared services from challenges/05-night-shift.

Add a short test that calculates the answers from the evidence alone and
compares them with the expected ones, for three different seeds.

Run "./ctf.sh check NN" until there are no errors, then "./ctf.sh up NN".
Give a reason for each remaining warning. If the specification is unclear or
contradicts itself, ask before you build. Do not commit.
```

Afterwards, go through the list "Before you commit" in
[CONTRIBUTING.md](../CONTRIBUTING.md), and delete the folder from `planned/`.
