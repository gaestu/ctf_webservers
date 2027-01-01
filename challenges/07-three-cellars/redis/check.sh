#!/bin/sh
# Health check. Loads the data on the first run and renews the expiring key
# before its time is over, because the instance runs for days.
set -eu
REDISCLI_AUTH="$(cat /data/keeper)"
export REDISCLI_AUTH
key="$(sed -n 's/^EXPIRE \([^ ]*\) .*/\1/p' /stock/redis.txt)"
if [ "$(redis-cli --user keeper TTL "$key")" -lt 7200 ]; then
  redis-cli --user keeper < /stock/redis.txt > /dev/null
fi
[ "$(redis-cli --user keeper TTL "$key")" -ge 7200 ]
