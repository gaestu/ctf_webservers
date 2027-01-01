# Handshake (trainer notes)

Contains spoilers. Participants only get [BRIEFING.md](BRIEFING.md).

- **Level:** medium
- **Flag format:** `CTF{handshake_<16 hex digits>}`
- **Flag location:** in the `report` service, shown once all answers are correct.
- **Terminal password:** `grep TERMINAL_PASSWORD .env`

Run `./deploy.sh` to start and `./deploy.sh flags` to show the current flag values.
`./deploy.sh reset` restores a clean state.

The faults and serial numbers are derived from `SEED`. They differ on every server and
change with `./deploy.sh rotate`. To show the answers of this server:

```bash
docker compose -p ctf-14-handshake exec report \
  python -c 'import os, evidence; print(evidence.create(os.environ["SEED"])[1])'
```

`report` creates the certificates when it starts, because their dates depend on the
current day. They are good for more than a year. `reset` creates new ones with the same answers.

`python3 test_evidence.py` verifies that the certificates lead to the expected
answers. It needs the `cryptography` package and OpenSSL.

Everyone shares the terminal account and can see the commands of others with
`ps`. Use a separate server for each person in an assessment.
