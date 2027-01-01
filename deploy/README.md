# Deploying on a Vultr server

[vultr-setup.sh](vultr-setup.sh) turns a fresh Ubuntu server into a running CTF
server: it installs Docker, clones this repository and starts the challenges.

## Settings

The script works as it is. Adjust the settings at the top if needed:

| Setting | Meaning |
| --- | --- |
| `CHALLENGES` | Challenges to start, by number, or `all` |
| `DOMAIN` | Empty for ports, or e.g. `ctf.example.com` for subdomains |
| `TLS` | `on` for automatic HTTPS certificates, only with `DOMAIN` |

## Create the server

1. Create a **firewall group** in Vultr first. Allow port 22 from your own
   address only. Allow the challenge ports (8000 + number, or 80 and 443 with
   `DOMAIN`) from the network of the participants.
2. Deploy an instance with **Ubuntu** (24.04 or newer) and at least 2 GB of memory.
   Plan 8 GB for all challenges. 18-specimen-drawer needs a CPU with AVX and about
   160 MB more for each person in its terminal.
   Attach the firewall group and your SSH key.
3. Paste the whole script as **cloud-init user-data**, or create it under
   Orchestration > Startup Scripts and select it for the instance.
4. With `DOMAIN`: point the DNS record `*.ctf.example.com` to the new server.
   Certificates are requested automatically once the record is active.

> Docker opens its ports past `ufw`, the firewall inside Ubuntu. Use the Vultr
> firewall group to restrict who can reach the challenges.

## On the server

```bash
tail -f /var/log/ctf-setup.log    # progress of the setup
/opt/ctf/ctf.sh status            # URLs
/opt/ctf/ctf.sh flags             # flags of this server
/opt/ctf/ctf.sh reset 02          # clean state for one challenge
git -C /opt/ctf pull && /opt/ctf/ctf.sh up 01 02 03    # update
```

Settings are in `/opt/ctf/config.env`. Every server generates its own flags.
Challenges start again by themselves after a reboot. Delete the server in Vultr
after the course.
