#!/bin/sh
# Writes the password file for the terminal, then starts nginx.
set -eu
umask 077
echo "guest:{PLAIN}$TERMINAL_PASSWORD" > /tmp/htpasswd
unset TERMINAL_PASSWORD
exec nginx -g 'daemon off;'
