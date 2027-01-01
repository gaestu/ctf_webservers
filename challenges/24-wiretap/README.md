# Wiretap (trainer notes)

Contains spoilers. Participants only get [BRIEFING.md](BRIEFING.md).

- **Level:** hard
- **Flag format:** `CTF{wiretap_<16 hex digits>}`
- **Flag location:** in the `report` service, shown once all answers are correct.
- **Terminal password:** `grep TERMINAL_PASSWORD .env`

Run `./deploy.sh` to start and `./deploy.sh flags` to show the current flag values.
`./deploy.sh reset` restores a clean state.

The database stores tenths as whole numbers. The application loses the minus
sign of values between -1 and 0, so `-4` becomes `0.4`. This happens in exactly
one reply. Other things in the recording are harmless: one station reports a
very high temperature that is also in the database, some requests ask for
imperial units, and a check is refused on port 9100 again and again.

The recording and the answers are derived from `SEED`. They differ on every server
and change with `./deploy.sh rotate`. To show the answers of this server:

```bash
docker compose -p ctf-24-wiretap exec report \
  python -c 'import os, evidence; print(evidence.create(os.environ["SEED"])[1])'
```

`python3 test_evidence.py` verifies that the recording leads to the expected answers.

Everyone shares the terminal account and can see the commands of others with
`ps`. Use a separate server for each person in an assessment.
