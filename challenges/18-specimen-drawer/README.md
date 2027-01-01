# Specimen Drawer (trainer notes)

Contains spoilers. Participants only get [BRIEFING.md](BRIEFING.md).

- **Level:** medium
- **Flag format:** `CTF{specimen_drawer_<16 hex digits>}`
- **Flag location:** in the `report` service, shown once all answers are correct.
- **Terminal password:** `grep TERMINAL_PASSWORD .env`

Run `./deploy.sh` to start and `./deploy.sh flags` to show the current flag values.
`./deploy.sh reset` restores a clean state.

The documents and answers are derived from `SEED`. They differ on every server and
change with `./deploy.sh rotate`. To show the answers of this server:

```bash
docker compose -p ctf-18-specimen-drawer exec report \
  python -c 'import os, evidence; print(evidence.create(os.environ["SEED"])[1])'
```

`python3 test_evidence.py` verifies that the documents lead to the expected answers.

The server needs a CPU with AVX for MongoDB, see `grep -c avx /proc/cpuinfo`, and about
3 GB of memory for 15 participants. The database is in memory and the only account
may read. If it stops, it starts again with fresh data within about 15 seconds.

Everyone shares the terminal account and can see the commands of others with
`ps`. Use a separate server for each person in an assessment.
