#!/bin/sh
# Nobody needs the password of the superuser, so each start gets a random one.
set -eu
POSTGRES_PASSWORD="$(od -An -N16 -tx1 /dev/urandom | tr -d ' \n')"
export POSTGRES_PASSWORD POSTGRES_DB=club
exec docker-entrypoint.sh "$@"
