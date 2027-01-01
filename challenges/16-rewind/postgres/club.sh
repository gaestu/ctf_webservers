#!/bin/sh
# Loads the files that the report service has created.
set -eu
for file in /database/*.sql; do
  psql -q -v ON_ERROR_STOP=1 --username postgres --dbname club --file "$file" > /dev/null
done
# From the next start on, the server is a standby without a primary. It refuses
# every change, so participants cannot alter data, settings or their password.
touch "$PGDATA/standby.signal"
