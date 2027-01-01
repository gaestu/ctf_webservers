#!/bin/sh
# Health check. The timeout of a session can be switched off, so long queries
# are also ended here.
set -eu
pg_isready -q -h 127.0.0.1 -d cellar
psql -q -d cellar -o /dev/null -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity
  WHERE usename = 'guest' AND state <> 'idle' AND xact_start < now() - interval '30 seconds'"
