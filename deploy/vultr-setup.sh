#!/bin/bash
# Sets up a fresh Ubuntu server with the CTF challenges.
#
# Paste the whole file into Vultr as cloud-init user-data or as a startup
# script and fill in the settings below in that copy. NEVER commit a copy that
# contains the deploy key. See deploy/README.md for the steps.
#
# Log on the server: /var/log/ctf-setup.log
set -euo pipefail

# ---- Settings ---------------------------------------------------------------

REPO_URL="git@github.com:gaestu/ctf_webservers.git"
REPO_BRANCH="main"

# Private, read-only deploy key of the GitHub repository.
DEPLOY_KEY="$(cat <<'KEY'
PASTE_DEPLOY_KEY_HERE
KEY
)"

# Challenges to start, or "all". 04 is left out because it does not start yet.
CHALLENGES="01 02 03"

# Empty: one port per challenge, http://SERVER-IP:8001 and so on.
# Set, e.g. ctf.example.com: one subdomain per challenge. Needs a DNS record
# *.ctf.example.com pointing to this server.
DOMAIN=""

# Only with DOMAIN: "on" requests Let's Encrypt certificates.
TLS="on"

# -----------------------------------------------------------------------------

INSTALL_DIR="/opt/ctf"
KEY_FILE="/root/.ssh/ctf_deploy_key"
KNOWN_HOSTS="/root/.ssh/ctf_known_hosts"
# Published at https://api.github.com/meta
GITHUB_HOST_KEY="github.com ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOMqqnkVzrm0SdG6UOoqKLsabgH5C9okWi0dh2l9GKJl"

log() { echo "[ctf-setup] $(date -u +%H:%M:%S) $*"; }
die() { log "ERROR: $*"; exit 1; }
apt_get() { apt-get -o DPkg::Lock::Timeout=600 -o Acquire::Retries=3 "$@"; }

install_docker() {
  if docker compose version > /dev/null 2>&1; then return; fi
  log "installing Docker"
  install -m 755 -d /etc/apt/keyrings
  curl -fsSL --retry 5 https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
  chmod a+r /etc/apt/keyrings/docker.asc
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
    > /etc/apt/sources.list.d/docker.list
  apt_get update -q
  apt_get install -yq docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
}

# Building the images needs more memory than the smallest plans offer.
ensure_swap() {
  local mem_mb
  mem_mb="$(awk '/^MemTotal/ {print int($2 / 1024)}' /proc/meminfo)"
  if (( mem_mb >= 2500 )) || [[ -n "$(swapon --show --noheadings)" ]]; then return; fi
  log "adding 2 GB swap"
  fallocate -l 2G /swapfile
  chmod 600 /swapfile
  mkswap /swapfile > /dev/null
  swapon /swapfile
  echo "/swapfile none swap sw 0 0" >> /etc/fstab
}

setup_deploy_key() {
  [[ "$REPO_URL" == git@github.com:* ]] || return 0
  if [[ "$DEPLOY_KEY" == *"PRIVATE KEY"* ]]; then
    install -m 700 -d /root/.ssh
    (umask 077; printf '%s\n' "$DEPLOY_KEY" | tr -d '\r' > "$KEY_FILE")
  fi
  [[ -f "$KEY_FILE" ]] || die "DEPLOY_KEY is not filled in"
  echo "$GITHUB_HOST_KEY" > "$KNOWN_HOSTS"
  export GIT_SSH_COMMAND="ssh -i $KEY_FILE -o IdentitiesOnly=yes -o UserKnownHostsFile=$KNOWN_HOSTS -o StrictHostKeyChecking=yes"
}

fetch_repo() {
  if [[ -d "$INSTALL_DIR/.git" ]]; then
    log "updating $INSTALL_DIR"
    git -C "$INSTALL_DIR" pull --ff-only
  else
    log "cloning $REPO_URL"
    git clone --branch "$REPO_BRANCH" "$REPO_URL" "$INSTALL_DIR"
  fi
  # Lets a later "git pull" on the server use the same key.
  if [[ -n "${GIT_SSH_COMMAND:-}" ]]; then git -C "$INSTALL_DIR" config core.sshCommand "$GIT_SSH_COMMAND"; fi
  chmod 700 "$INSTALL_DIR"
}

public_ip() {
  local ip
  ip="$(curl -fsS -m 3 http://169.254.169.254/v1/interfaces/0/ipv4/address 2> /dev/null || true)"
  [[ "$ip" =~ ^[0-9]+(\.[0-9]+){3}$ ]] || ip="$(hostname -I | awk '{print $1}')"
  echo "$ip"
}

write_config() {
  # Keeps changes made on the server when the script runs again.
  if [[ -f "$INSTALL_DIR/config.env" ]]; then return; fi
  {
    echo "CTF_BIND=0.0.0.0"
    if [[ -n "$DOMAIN" ]]; then
      echo "CTF_MODE=subdomain"
      echo "CTF_DOMAIN=$DOMAIN"
      echo "CTF_TLS=$TLS"
    else
      echo "CTF_MODE=port"
      echo "CTF_HOST=$(public_ip)"
    fi
  } > "$INSTALL_DIR/config.env"
}

main() {
  [[ $EUID -eq 0 ]] || die "run this script as root"
  grep -q '^ID=ubuntu$' /etc/os-release || die "this script supports Ubuntu only"
  export HOME=/root DEBIAN_FRONTEND=noninteractive NEEDRESTART_MODE=a

  log "installing base packages"
  apt_get update -q
  apt_get install -yq ca-certificates curl git openssh-client

  setup_deploy_key
  fetch_repo
  write_config
  ensure_swap
  install_docker
  systemctl enable --now docker

  log "starting challenges: $CHALLENGES"
  # shellcheck disable=SC2086
  "$INSTALL_DIR/ctf.sh" up $CHALLENGES
  log "done. Manage the challenges with $INSTALL_DIR/ctf.sh"
}

touch /var/log/ctf-setup.log
chmod 600 /var/log/ctf-setup.log
main "$@" 2>&1 | tee -a /var/log/ctf-setup.log
