# Adding a challenge

This guide is for people and AI models that add challenges to this repository.
It covers the framework: files, flags, networks, container rules and testing.
The idea behind a challenge and its solution come from the author.

Rules marked **[check]** are verified by `./ctf.sh check`. The others need a
human eye.

## Overview

```bash
./ctf.sh new 05-my-name medium   # 1. create a runnable, empty challenge
grep -rn TODO challenges/05-my-name   # 2. fill in the application and texts
./ctf.sh check 05                # 3. verify the rules below
./ctf.sh up 05                   # 4. build, start and try it
```

`new` copies [tools/template/](tools/template/) and fills in the names. Without
a number, it takes the next free one. The level defaults to `easy`.

`up` also adds the new port to the gateway and recreates it. Running challenges
are unreachable for a moment, so do not do this during a course.

## Files

| File | Purpose |
| --- | --- |
| `challenge.conf` | Level and the names of all generated variables |
| `docker-compose.yml` | Services, networks and limits |
| `deploy.sh` | Identical in every challenge, do not edit **[check]** |
| `BRIEFING.md` | The only text participants get |
| `README.md` | Trainer notes with the flag location |
| `app/` or similar | One folder with a `Dockerfile` per self-built service |

### Name and number

- The folder is called `NN-short-name`: two digits, then lower case letters,
  digits and dashes. **[check]**
- The number sets the port: 8000 + NN. Number and short name must both be
  unique. **[check]**

### challenge.conf

```bash
LEVEL=hard
FLAGS=(FLAG_USER FLAG_ROOT)
SECRETS=(DB_PASSWORD)
```

- `LEVEL` is `easy`, `medium`, `hard` or `expert`. **[check]**
- `FLAGS` lists one variable per flag: `FLAG`, or `FLAG_<SUFFIX>` for several. **[check]**
- `SECRETS` lists random values that the services need, such as passwords and
  signing keys. Use `SECRETS=()` if there are none.

## Flags and secrets

On the first start, `ctf.sh` writes a random value for every variable to
`challenges/<id>/.env`. Git ignores this file.

| Variable | Value for `04-inkwell` |
| --- | --- |
| `FLAG` | `CTF{inkwell_<16 hex digits>}` |
| `FLAG_USER` | `CTF{inkwell_user_<16 hex digits>}` |
| any secret | 32 hex digits |

Dashes in the name become underscores: `02-card-catalogue` has
`CTF{card_catalogue_...}`.

- Never write a real flag or a generated secret to any other file. **[check]**
- Every declared variable is used in `docker-compose.yml`, and every variable
  used there is declared. **[check]**
- Pass values at runtime with `environment`, never as a build argument. Build
  arguments stay in the image. **[check]**
- Write `${FLAG:?run deploy.sh to generate it}`, so that a missing value stops
  the start with a clear message.
- Give a flag only to the service that holds it.
- The application must work with any value, because `rotate` replaces them all.

## Containers

Participants attack these containers, and all of them share one instance. The
rules protect the server and keep the challenge usable for the others.

Every service needs:

- `cap_drop: [ALL]` **[check]**
- `mem_limit`, `pids_limit` and `cpus` **[check]**
- a health check, in the `Dockerfile` or in `docker-compose.yml`. `up` waits
  for it. **[check]**
- `restart: unless-stopped`

Never use:

- `ports`, only the gateway publishes ports **[check]**
- `privileged`, devices, or host namespaces such as `network_mode: host` **[check]**
- mounts from outside the challenge folder, above all the Docker socket, or
  writable bind mounts **[check]**

The following are the default. Leaving one out gives a warning. That is fine if
the challenge needs it and a comment in `docker-compose.yml` says why:

- `security_opt: ["no-new-privileges:true"]`
- `read_only: true`, with a size-limited `tmpfs` for paths that must be writable
- no `cap_add`
- an image tag with a version, such as `postgres:17-alpine`

Run the application as an unprivileged user (`USER nobody`).

### Networks

```yaml
services:
  web:
    networks:
      edge:
        aliases: [05-my-name]
      backend:
  db:
    networks: [backend]

networks:
  edge:
    name: ctf-05-my-name
    external: true    # created by ctf.sh
  backend:
    internal: true
```

- Exactly one service joins the external network `ctf-<id>`, with the folder
  name as its alias. **[check]**
- That service speaks HTTP on port 8080. The gateway expects it there.
- Any other network has `internal: true`. **[check]**
- `ctf.sh` assigns fixed subnets, `CTF_SUBNET.NN.0/24` per challenge, because
  Docker runs out of networks otherwise. Do not set subnets yourself. A challenge
  can have up to eight networks.
- There is no internet access at runtime. Install everything during the build,
  and do not load fonts, scripts or images from other sites.

### State

`reset` removes the containers and volumes and starts again. Afterwards the
challenge must be exactly as on the first day.

- Create all data at startup or during the build.
- Keep changing data in `tmpfs`, not in the challenge folder.
- Assume that many people use the instance at once. One participant should not
  be able to change or delete what the others need.
- Limit request sizes, query times and uploads.

For challenges with a browser terminal, copy [challenges/05-night-shift](challenges/05-night-shift/).
Everyone works there as the same user, which needs extra care:

- `HOME` must not be writable. A start file there would run for everyone.
- `web` listens on the address of `EDGE_ALIAS` only. Otherwise the answer page
  could be reached from the terminal, past the limit on attempts.

## Texts

Write everything in English, in short and plain sentences.

`BRIEFING.md` contains the level, one or two sentences of story, the goal, the
flag format and the closing rules from the template. **[check]** It must not
name the weakness, a tool or a file path.

`README.md` starts with the spoiler note and states the level, the flag format
and the flag location. **[check]** If you add more trainer notes, put them here
and nowhere else.

Use invented companies, people and domains. For domains, use `.example`.

## Style

- Keep it small. The existing web applications have one source file of 30 to
  200 lines, a few templates and one style sheet.
- The story should explain why the application exists and behaves as it does.
- Python services use `python:3.13-slim`, Flask and Gunicorn, with version
  ranges as in the template. Other stacks are fine if the challenge needs them.
- Comments explain decisions that protect the shared instance. Remember that
  participants may get to see the source code.

## Before you commit

1. `./ctf.sh check NN` shows no errors, and every warning has a reason.
2. `./ctf.sh up NN` succeeds, and the site works at the URL it shows.
3. The author has solved the challenge from start to finish, using only the
   briefing and the URL. Each flag matches `./ctf.sh flags NN`.
4. There is no unintended shortcut to the flag, for example in an error page, a
   static file or the HTML source.
5. `./ctf.sh reset NN` brings back a clean state, and the solution still works.
6. `./ctf.sh rotate NN` creates new flags, and the solution still works.
7. The table in [README.md](README.md) has a row for the challenge.
8. `git status` shows no `.env` or other generated file.

To remove a challenge, run `./ctf.sh down NN` before you delete its folder.

## Working with an AI model

Give the model access to the repository, or paste this file and the contents of
`tools/template/`. Then describe the task in your own words, for example:

```text
Read CONTRIBUTING.md and follow it.

Create the challenge NN-name with the level LEVEL.
Story: ...
Learning goal: ...
Intended path for participants: ...
Flag location: ...

Start with "./ctf.sh new NN-name LEVEL". Only change files in that folder and
add the row in README.md. Run "./ctf.sh check NN" until there are no errors.
List the remaining warnings with a reason for each. Do not commit.
```

- Create one challenge per session, which keeps the review manageable.
- Decide on the learning goal and the intended path yourself. Without them,
  results tend to be generic.
- A passing check says nothing about whether a challenge can be solved or is any
  good. Go through the list above yourself, especially items 3 and 4.
- Read the changes before you start the challenge for the first time.
