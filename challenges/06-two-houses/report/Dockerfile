# The configuration files of the packages, as in ../servers/Dockerfile.
FROM debian:trixie-slim AS packages
RUN apt-get update && apt-get install -y --no-install-recommends apache2 nginx
RUN mkdir -p /packages/nginx /packages/apache2/conf-available \
 && cp /etc/nginx/mime.types /etc/nginx/fastcgi_params /etc/nginx/proxy_params /packages/nginx/ \
 && cp -r /etc/apache2/apache2.conf /etc/apache2/envvars /etc/apache2/magic /etc/apache2/mods-available /packages/apache2/ \
 && cp /etc/apache2/conf-available/charset.conf /etc/apache2/conf-available/security.conf /packages/apache2/conf-available/

FROM python:3.13-slim
WORKDIR /app
RUN pip install --no-cache-dir "flask>=3.1,<4" "gunicorn>=23,<27"
COPY --from=packages /packages packages
COPY . .
RUN install -d -o nobody -g nogroup /evidence/config /evidence/pages
USER nobody
EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=3s --start-period=20s --start-interval=1s \
  CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8080/healthz', timeout=2)"]
CMD ["gunicorn", "--bind=0.0.0.0:8080", "--workers=1", "--threads=4", "--worker-tmp=/dev/shm", "app:app"]
