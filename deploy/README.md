# Deploying on a Vultr server

[vultr-setup.sh](vultr-setup.sh) turns a fresh Ubuntu server into a running CTF
server: it installs Docker, clones this repository and starts the challenges.

## Once: create a deploy key

The repository is private, so the server needs a key. A deploy key can read this
one repository and nothing else. Run this on your own machine:

```bash
ssh-keygen -t ed25519 -N "" -C ctf-server -f ~/.ssh/ctf_deploy_key
gh repo deploy-key add ~/.ssh/ctf_deploy_key.pub --repo gaestu/ctf_webservers --title ctf-server
```

## Fill in the script

This writes a copy with your key to `~/vultr-setup.filled.sh`:

```bash
(umask 077; sed -e "/^PASTE_DEPLOY_KEY_HERE$/{r $HOME/.ssh/ctf_deploy_key" -e "d}" \
  deploy/vultr-setup.sh > ~/vultr-setup.filled.sh)
```

Adjust the settings at the top of the copy if needed:

| Setting | Meaning |
| --- | --- |
| `CHALLENGES` | Challenges to start, by number, or `all` |
| `DOMAIN` | Empty for ports, or e.g. `ctf.example.com` for subdomains |
| `TLS` | `on` for automatic HTTPS certificates, only with `DOMAIN` |

The copy contains a private key. Do not commit or share it.

## Create the server

1. Create a **firewall group** in Vultr first. Allow port 22 from your own
   address only. Allow the challenge ports (8001-8004, or 80 and 443 with
   `DOMAIN`) from the network of the participants.
2. Deploy an instance with **Ubuntu 24.04 LTS** and at least 2 GB of memory.
   Attach the firewall group and your SSH key.
3. Paste the filled-in script as **cloud-init user-data**, or create it under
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
