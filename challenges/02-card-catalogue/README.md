# Card Catalogue (trainer notes)

Contains spoilers. Participants only get [BRIEFING.md](BRIEFING.md).

- **Level:** medium
- **Flag format:** `CTF{card_catalogue_<16 hex digits>}`
- **Flag location:** in the PostgreSQL database `library`, table `closed_stacks.holdings`, column `remark`.

Run `./deploy.sh` to start and `./deploy.sh flags` to show the current flag values.
`./deploy.sh reset` restores a clean state.
