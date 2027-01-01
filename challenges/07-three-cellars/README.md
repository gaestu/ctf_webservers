# Three Cellars (trainer notes)

Contains spoilers. Participants only get [BRIEFING.md](BRIEFING.md).

- **Level:** medium
- **Flag format:** `CTF{three_cellars_<16 hex digits>}`
- **Flag location:** in the `report` service, shown once all answers are correct.
- **Terminal password:** `grep TERMINAL_PASSWORD .env`

Run `./deploy.sh` to start and `./deploy.sh flags` to show the current flag values.
`./deploy.sh reset` restores a clean state.

The data and answers are derived from `SEED`. They differ on every server and
change with `./deploy.sh rotate`. To show the answers of this server:

```bash
docker compose -p ctf-07-three-cellars exec report \
  python -c 'import os, evidence; print(evidence.create(os.environ["SEED"])[1])'
```

`python3 test_evidence.py` verifies that the data leads to the expected answers.

The databases are in memory and read-only. PostgreSQL runs as a standby without
a primary, MariaDB with `read_only`, and Redis with an account for read commands.
If a database stops, it starts again with fresh data within a few seconds.

Everyone shares the terminal account and can see the commands of others with
`ps`. Use a separate server for each person in an assessment.
