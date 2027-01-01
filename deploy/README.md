# Deploying on a Vultr server

[vultr-setup.sh](vultr-setup.sh) turns a fresh Ubuntu server into a running CTF
server: it installs Docker, clones this repository and starts the challenges.

## With the control panel

The panel runs on your computer, creates servers with the Vultr API and controls
them over SSH. It needs Python 3.11 or newer, Git and SSH. No login on the
server is necessary.

1. In Vultr, open Account > API and enable the API. Under "Access Control", allow
   the public IP address of your computer.
2. Copy `config.env.example` to `config.env`, enter the key as `CTF_VULTR_KEY` and
   run `chmod 600 config.env`. Git ignores this file.
3. Run `./ctf.sh panel` and open <http://localhost:8100>.
4. Choose "New server". After a few minutes, the challenges are running, and
   "Task" shows what the participants read, without flags. "Flags" shows the flags,
   terminal passwords and a briefing to pass on.

- Servers get the challenges from GitHub. Push your changes first and choose the
  right branch.
- The firewall allows SSH from your address, and the challenges from the addresses
  you enter. If your own address changes, use "Access" to update it, and the
  access control of the API in Vultr too.
- **A server costs money until you delete it**, even if all challenges are stopped.
- The API key gives full access to your Vultr account. Anyone who can use your
  computer while the panel is running can use it too.
- The panel only shows and deletes servers with the tag `ctf-panel`. Its SSH key is
  in `gateway/generated/panel/`. Without this folder, it can no longer control
  existing servers, but still delete them.

`python3 tools/panel/test_panel.py` tests the panel without creating anything.

The rest of this page describes the way without the panel.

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
