# Rewind (trainer notes)

Contains spoilers. Participants only get [BRIEFING.md](BRIEFING.md).

- **Level:** hard
- **Flag format:** `CTF{rewind_<16 hex digits>}`
- **Flag location:** in the `report` service, shown once all answers are correct.
- **Terminal password:** `grep TERMINAL_PASSWORD .env`

Run `./deploy.sh` to start and `./deploy.sh flags` to show the current flag values.
`./deploy.sh reset` restores a clean state.

The backup, the log, the database and the answers are derived from `SEED`. They
differ on every server and change with `./deploy.sh rotate`. To show the answers
of this server:

```bash
docker compose -p ctf-16-rewind exec report \
  python -c 'import os, evidence; print(evidence.create(os.environ["SEED"])[1])'
```

`python3 test_evidence.py` verifies that the evidence leads to the expected answers.

What makes it hard: the log mixes several sessions. A `COMMIT` after an error, a
savepoint and a timeout undo changes, the monthly fee changes many accounts at
once, and one transaction is still open at the time in question. The times in the
journal are those of the start of each transaction. The last session turns the log
off, so its change is only visible in the database.

`postgres` runs as a standby without a primary. It refuses every change and loads
its data again at each start.

Everyone shares the terminal account and can see the commands of others with
`ps`. Use a separate server for each person in an assessment.
