#!/bin/sh
# Writes the password file for the terminal, then starts nginx.
set -eu
umask 077
echo "guest:{PLAIN}$TERMINAL_PASSWORD" > /tmp/htpasswd
unset TERMINAL_PASSWORD

# Listen on the network of the gateway only. Otherwise the report page could be
# reached from the terminal, past the limit on submitted answers.
address="$(getent ahostsv4 "$EDGE_ALIAS" | awk 'NR == 1 {print $1}')"
[ -n "$address" ] || { echo "cannot resolve $EDGE_ALIAS" >&2; exit 1; }
printf 'listen %s:8080;\nlisten 127.0.0.1:8080;\n' "$address" > /tmp/listen.conf
exec nginx -g 'daemon off;'
