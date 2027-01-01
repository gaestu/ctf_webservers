# Status Page (trainer notes)

Contains spoilers. Participants only get [BRIEFING.md](BRIEFING.md).

- **Level:** easy
- **Flag format:** `CTF{status_page_<16 hex digits>}`
- **Flag location:** in the `web` service, in the header `Lamp-Flag` of a reply with status 304 at station 5.

Run `./deploy.sh` to start and `./deploy.sh flags` to show the current flag values.
`./deploy.sh reset` restores a clean state.

| Station | Topic | Where the code is |
| --- | --- | --- |
| 1 | Redirect | Header `Lamp-Code` of the reply with status 302 |
| 2 | Methods | Reply to `PUT`, `Allow` names the methods |
| 3 | Content negotiation | JSON version of the report |
| 4 | Ranges | 80 bytes in the middle of the logbook |
| 5 | Conditional requests | Header `Lamp-Flag` of the reply with status 304 |

The codes are derived from `SEED`. They differ on every server and change with
`./deploy.sh rotate`. The server stores nothing. To show the codes for stations 2 to 5:

```bash
docker compose -p ctf-12-status-page exec web python -c 'import app; print(app.CODES)'
```

`python3 test_stations.py http://localhost:8012` solves all stations of a running
server. Without an address, it tests the application with many seeds and needs Flask.
