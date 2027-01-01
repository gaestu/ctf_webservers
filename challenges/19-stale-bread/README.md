# Stale Bread (trainer notes)

Contains spoilers. Participants only get [BRIEFING.md](BRIEFING.md).

- **Level:** medium
- **Flag format:** `CTF{stale_bread_<16 hex digits>}`
- **Flag location:** in the `report` service, shown once all answers are correct.
- **Terminal password:** `grep TERMINAL_PASSWORD .env`

Run `./deploy.sh` to start and `./deploy.sh flags` to show the current flag values.
`./deploy.sh reset` restores a clean state.

The configuration, logs and answers are derived from `SEED`. They differ on every
server and change with `./deploy.sh rotate`. To show the answers of this server:

```bash
docker compose -p ctf-19-stale-bread exec report \
  python -c 'import os, evidence; print(evidence.create(os.environ["SEED"])[1])'
```

`python3 test_evidence.py` verifies that the logs lead to the expected answers.

`cache` and `origin` run with the configuration from the evidence, so that
participants can look at real headers. All answers come from the configuration
and the saved logs, so requests to these servers cannot change them.

Everyone shares the terminal account and can see the commands of others with
`ps`. Use a separate server for each person in an assessment.
