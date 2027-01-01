FROM postgres:17-alpine
COPY club.sh /docker-entrypoint-initdb.d/
COPY --chmod=755 entrypoint.sh /entrypoint.sh
USER postgres
# TCP on purpose: the temporary server used during init only has a socket.
HEALTHCHECK --interval=5s --timeout=3s --start-period=60s --start-interval=1s \
  CMD ["pg_isready", "-q", "-h", "127.0.0.1", "-d", "club"]
ENTRYPOINT ["/entrypoint.sh"]
CMD ["postgres", "-c", "shared_buffers=32MB", "-c", "max_connections=80", "-c", "max_wal_size=64MB", \
     "-c", "temp_file_limit=32MB", "-c", "max_parallel_workers_per_gather=0", "-c", "wal_retrieve_retry_interval=1h"]
