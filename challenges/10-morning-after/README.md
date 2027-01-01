# Morning After (trainer notes)

Contains spoilers. Participants only get [BRIEFING.md](BRIEFING.md).

- **Level:** expert
- **Flag format:** `CTF{morning_after_<16 hex digits>}`
- **Flag location:** in the `report` service, shown once all answers are correct.
- **Terminal password:** `grep TERMINAL_PASSWORD .env`

Run `./deploy.sh` to start and `./deploy.sh flags` to show the current flag values.
`./deploy.sh reset` restores a clean state.

The copy of the server and the answers are derived from `SEED`. They differ on every server and
change with `./deploy.sh rotate`. To show the answers of this server:

```bash
docker compose -p ctf-10-morning-after exec report \
  python -c 'import os, evidence; print(evidence.create(os.environ["SEED"])[1])'
```

All traces are inert. PHP files only contain a comment, and nothing from the copy
is ever run. The times of the files are in `filelist-after.txt`, because a volume
does not keep the change times.

`python3 test_evidence.py` verifies that the copy leads to the expected answers.

Everyone shares the terminal account and can see the commands of others with
`ps`. Use a separate server for each person in an assessment.
