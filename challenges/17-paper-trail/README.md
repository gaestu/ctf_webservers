# Paper Trail (trainer notes)

Contains spoilers. Participants only get [BRIEFING.md](BRIEFING.md).

- **Level:** hard
- **Flag format:** `CTF{paper_trail_<16 hex digits>}`
- **Flag location:** in the `report` service, shown once all answers are correct.
- **Terminal password:** `grep TERMINAL_PASSWORD .env`

Run `./deploy.sh` to start and `./deploy.sh flags` to show the current flag values.
`./deploy.sh reset` restores a clean state.

The changes and the answers are derived from `SEED`. They differ on every server
and change with `./deploy.sh rotate`. To show the answers of this server:

```bash
docker compose -p ctf-17-paper-trail exec report \
  python -c 'import os, evidence; print(evidence.compose(os.environ["SEED"])[4])'
```

At each start, `report` runs a temporary MariaDB server that writes the two binary
logs, so the first page takes a few seconds longer. `python3 test_evidence.py`
verifies that the logs lead to the expected answers. It needs Docker.

What makes it hard: the two changes of the owner are in different files, and the
last transaction also changes rows of another table. Two days later, an
`ALTER TABLE` moved the column of the owner, so the structure file does not fit to
the decisive entries.

Everyone shares the terminal account and can see the commands of others with
`ps`. Use a separate server for each person in an assessment.
