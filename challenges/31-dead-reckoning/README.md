# Dead Reckoning (trainer notes)

Contains spoilers. Participants only get [BRIEFING.md](BRIEFING.md).

- **Level:** expert
- **Flag format:** `CTF{dead_reckoning_<16 hex digits>}`
- **Flag location:** in the `report` service, shown once all answers are correct.
- **Terminal password:** `grep TERMINAL_PASSWORD .env`

Run `./deploy.sh` to start and `./deploy.sh flags` to show the current flag values.
`./deploy.sh reset` restores a clean state.

About 60,000 lines in seven formats. Six clocks are wrong by up to five minutes and
drift by up to four seconds per hour. Two of them jump once. A way to the answers:

1. Only the container that was released twice has two answered calls between the
   same two services. Nine others were only repeated after timeouts.
2. Calls with the same path and size on both sides give the difference between two
   clocks. It changes slowly, and a jump shows up at all neighbours of a service.
3. With these differences, convert the first line of the second release in every
   log to the reference clock. Sorted by the written times, the origin, the
   time and the order are wrong.

Short times without traffic in all logs hide the gap that a jump leaves.

The logs and answers are derived from `SEED`. They differ on every server and
change with `./deploy.sh rotate`. To show the answers of this server:

```bash
docker compose -p ctf-31-dead-reckoning exec report \
  python -c 'import os, evidence; print(evidence.create(os.environ["SEED"])[1])'
```

`evidence.py` only uses a case if the calls in the logs limit every answer to one
value. `python3 test_evidence.py` solves the challenge from the exported files and
shows how clear the answers are. `python3 test_evidence.py 100 20` does this for 20
seeds from 100.

Everyone shares the terminal account and can see the commands and the files in
`/tmp` of others. Use a separate server for each person in an assessment.
