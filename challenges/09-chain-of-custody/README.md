# Chain of Custody (trainer notes)

Contains spoilers. Participants only get [BRIEFING.md](BRIEFING.md).

- **Level:** hard
- **Flag format:** `CTF{chain_of_custody_<16 hex digits>}`
- **Flag location:** in the `report` service, shown once all answers are correct.
- **Terminal password:** `grep TERMINAL_PASSWORD .env`

Run `./deploy.sh` to start and `./deploy.sh flags` to show the current flag values.
`./deploy.sh reset` restores a clean state.

The logs and answers are derived from `SEED`. They differ on every server and
change with `./deploy.sh rotate`. To show the answers of this server:

```bash
docker compose -p ctf-09-chain-of-custody exec report \
  python -c 'import os, evidence; print(evidence.create(os.environ["SEED"])[1])'
```

`python3 test_evidence.py` verifies that the logs lead to the expected answers.

Everyone shares the terminal account and can see the commands of others with
`ps`. Use a separate server for each person in an assessment.

The log of the database has the format of PostgreSQL 17 with `log_statement = all`.
