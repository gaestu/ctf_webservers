#!/usr/bin/env bash
# Deploys this challenge only. Usage: ./deploy.sh [up|down|reset|rotate|status|flags|logs]
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec "$here/../../ctf.sh" "${1:-up}" "$(basename "$here")"
