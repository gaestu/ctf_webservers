# Signal Box (trainer notes)

Contains spoilers. Participants only get [BRIEFING.md](BRIEFING.md).

- **Level:** expert
- **Flag format:** `CTF{signal_box_<16 hex digits>}`
- **Flag location:** in the `web` service, returned with a correct answer to the 16 final requests.

Run `./deploy.sh` to start and `./deploy.sh flags` to show the current flag values.
`./deploy.sh reset` restores a clean state and ends all sessions.

Every session has its own rules, derived from `SEED` and the random token. There is
no common solution to pass on. Participants can start a new session after a wrong
answer, with new rules. The reply with the flag shows the number of test requests
used (`tests_used`), which allows comparing people and agents.

The page describes all kinds of rules and their order, but not their values. A way
to the solution: `POST` requests never touch the cache, so use them for the path
rules, the rewriting and the split. Then find the override, and the cache last.
Write a model of the box in code and check it against all replies before you end
the test phase.

`test_solver.py` does this with the public API alone and needs about 44 test requests:

```bash
python3 test_solver.py 20 http://localhost:8033   # 20 sessions on this server
docker run --rm -v "$PWD:/c:ro" --entrypoint python ctf-33-signal-box-web /c/test_solver.py 100
```

Sessions are kept in memory, so Gunicorn must run with one worker. They end after
two hours or when the container restarts. Each address can have 60 sessions, and
the server 2000. Everyone behind the same gateway or NAT counts as one address.
