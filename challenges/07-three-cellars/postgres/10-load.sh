# Sourced by the entrypoint of the image, while the server only has a local socket.
psql -q -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f /stock/postgres.sql

# Only the account of the participants can connect over the network.
cat > "$PGDATA/pg_hba.conf" <<'HBA'
local all    all       trust
host  cellar guest all trust
HBA

# The server starts as a standby without a primary. Nobody can change anything
# there, not even the settings of the shared account.
touch "$PGDATA/standby.signal"
