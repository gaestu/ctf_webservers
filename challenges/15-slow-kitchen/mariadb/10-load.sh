# Sourced by the entrypoint of the image, while the server only has a local socket.
docker_process_sql --database="$MARIADB_DATABASE" < /data/restaurant.sql
docker_process_sql --database=mysql <<< "CREATE USER guest@'%' IDENTIFIED BY 'kitchen' WITH MAX_USER_CONNECTIONS 40 MAX_STATEMENT_TIME 10;
GRANT SELECT ON $MARIADB_DATABASE.* TO guest@'%';"
