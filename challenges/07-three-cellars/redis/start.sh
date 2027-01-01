#!/bin/sh
# The participants may only read. The other account has a random password.
set -eu
umask 077
password="$(head -c 24 /dev/urandom | od -An -tx1 | tr -d ' \n')"
echo "$password" > /data/keeper
cat > /data/users.acl <<ACL
user default off
user keeper on >$password ~* +@all
user guest on >cellar ~* +@read +@connection -@blocking -@dangerous +keys +info +acl|whoami
ACL
exec redis-server --aclfile /data/users.acl --dir /data --save "" --appendonly no \
  --maxmemory 48mb --maxclients 200 --timeout 1800
