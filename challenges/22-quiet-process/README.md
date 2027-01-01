# Quiet Process (trainer notes)

Contains spoilers. Participants only get [BRIEFING.md](BRIEFING.md).

- **Level:** expert
- **Flag format:** `CTF{quiet_process_<16 hex digits>}`
- **Flag location:** in the `report` service, shown once all answers are correct.
- **Terminal password:** `grep TERMINAL_PASSWORD .env`

Run `./deploy.sh` to start and `./deploy.sh flags` to show the current flag values.
`./deploy.sh reset` restores a clean state.

The processes, jobs and answers are derived from `SEED`. They differ on every server and
change with `./deploy.sh rotate`. To show the answers of this server:

```bash
docker compose -p ctf-22-quiet-process exec report \
  python -c 'import os, evidence; print(evidence.create(os.environ["SEED"])[1])'
```

The `shell` container runs the processes next to the terminal. Participants can
stop them, but a supervisor starts each one again with the same files and port.
It reads the plan for the processes from a volume that participants cannot open.
The file system `/var/log/news` is nearly full on purpose.

`python3 test_evidence.py` verifies that the processes lead to the expected answers.

Everyone shares the terminal account and can see the commands of others with
`ps`. Use a separate server for each person in an assessment.
