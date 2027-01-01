#!/bin/sh
# Health check. The timeout of a session can be switched off, so long queries
# are also ended here.
set -eu
# The temporary server during the first start has no network.
[ "$(mariadb -N -e 'SELECT @@skip_networking')" = 0 ]
mariadb -N -e "SELECT CONCAT('KILL ', id, ';') FROM information_schema.processlist
  WHERE user = 'guest' AND command <> 'Sleep' AND time > 30" | mariadb --force
