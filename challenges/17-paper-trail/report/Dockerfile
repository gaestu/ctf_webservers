FROM python:3.13-alpine3.22
WORKDIR /app
# The same version as in the terminal. It runs only while the evidence is created.
RUN apk add --no-cache mariadb mariadb-client \
  && pip install --no-cache-dir "flask>=3.1,<4" "gunicorn>=23,<27"
RUN install -d -o nobody -g nogroup /evidence /opt/mariadb
USER nobody
RUN mariadb-install-db --no-defaults --datadir=/opt/mariadb --innodb-log-file-size=8M \
  --auth-root-authentication-method=normal --skip-test-db > /dev/null
COPY . .
EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=3s --start-period=90s --start-interval=1s \
  CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8080/healthz', timeout=2)"]
CMD ["gunicorn", "--bind=0.0.0.0:8080", "--workers=1", "--threads=4", "--timeout=120", "--worker-tmp=/dev/shm", "app:app"]
