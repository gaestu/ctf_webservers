# Both servers find their configuration and pages in volumes that "report" fills.
FROM debian:trixie-slim AS nginx
RUN apt-get update && apt-get install -y --no-install-recommends nginx && rm -rf /var/lib/apt/lists/* \
 && rm -rf /etc/nginx /srv && ln -s /evidence/config/nginx /etc/nginx && ln -s /evidence/pages/nginx/srv /srv \
 && ln -sf /dev/null /var/log/nginx/access.log && ln -sf /dev/stderr /var/log/nginx/error.log
USER www-data
EXPOSE 80
HEALTHCHECK --interval=10s --timeout=3s --start-period=20s --start-interval=1s \
  CMD ["bash", "-c", "exec 3<>/dev/tcp/127.0.0.1/80 && printf 'GET / HTTP/1.0\r\n\r\n' >&3 && grep -q '200 OK' <&3"]
CMD ["nginx", "-g", "daemon off;"]

FROM debian:trixie-slim AS apache
RUN apt-get update && apt-get install -y --no-install-recommends apache2 && rm -rf /var/lib/apt/lists/* \
 && rm -rf /etc/apache2 /srv /var/www && ln -s /evidence/config/apache2 /etc/apache2 \
 && ln -s /evidence/pages/apache/srv /srv && ln -s /evidence/pages/apache/var/www /var/www \
 && chmod 755 /var/log/apache2 && ln -sf /dev/null /var/log/apache2/access.log && ln -sf /dev/stderr /var/log/apache2/error.log
USER www-data
EXPOSE 80
STOPSIGNAL SIGWINCH
HEALTHCHECK --interval=10s --timeout=3s --start-period=20s --start-interval=1s \
  CMD ["bash", "-c", "exec 3<>/dev/tcp/127.0.0.1/80 && printf 'GET / HTTP/1.0\r\n\r\n' >&3 && grep -q '200 OK' <&3"]
CMD ["bash", "-c", ". /etc/apache2/envvars && mkdir -p /run/lock $APACHE_RUN_DIR $APACHE_LOCK_DIR && exec apache2 -D FOREGROUND -c 'ServerName localhost'"]
