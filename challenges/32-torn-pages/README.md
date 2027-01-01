# Torn Pages (trainer notes)

Contains spoilers. Participants only get [BRIEFING.md](BRIEFING.md).

- **Level:** expert
- **Flag format:** `CTF{torn_pages_<16 hex digits>}`
- **Flag location:** in the `report` service, shown once all answers are correct.
- **Terminal password:** `grep TERMINAL_PASSWORD .env`

Run `./deploy.sh` to start and `./deploy.sh flags` to show the current flag values.
`./deploy.sh reset` restores a clean state.

The data and the answers are derived from `SEED`. They differ on every server and
change with `./deploy.sh rotate`. To show the answers of this server:

```bash
docker compose -p ctf-32-torn-pages exec report \
  python -c 'import os, evidence; print(evidence.create(os.environ["SEED"])[1])'
```

On the first start, `archive` runs a real PostgreSQL server, keeps some of its
files and solves the questions once with [archive/reader.py](archive/reader.py). It
only publishes the files if the answers are right and all old row versions are
still there. This file is also a complete example solution. If
you change the generator, run `./deploy.sh reset`, so that `archive` starts again.

`python3 test_evidence.py` does the same for 50 seeds and then asks the complete
server for the answers that SQL can give. It needs Docker.

What makes it hard:

- Names of tables were changed, taken over by other tables, and changed back by a
  rollback. All versions are still in the file of `pg_class`.
- The decisive row versions do not say whether their transaction was committed.
- The last change of the holding has a lower transaction ID than the one before.
- The column `shelf` was dropped and added again, next to a column that looks the same.
- Locked rows look like deleted ones, and old loans do not contain their fee.

Everyone shares the terminal account and can see the commands of others with
`ps`. Use a separate server for each person in an assessment, and remind groups
that files in `/tmp` are visible to others.
