# Sourced by the entrypoint of the image, while the server only has a local socket.
docker_process_sql --database="$MARIADB_DATABASE" < /stock/mariadb.sql
