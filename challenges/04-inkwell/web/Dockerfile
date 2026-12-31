FROM php:8.4-apache
RUN apt-get update \
  && apt-get install -y --no-install-recommends sudo \
  && rm -rf /var/lib/apt/lists/* \
  && useradd --create-home --gid operator --shell /bin/bash operator \
  && mkdir -p /srv/spool /etc/inkwell

COPY apache.conf /etc/apache2/conf-enabled/inkwell.conf
COPY php.ini /usr/local/etc/php/conf.d/inkwell.ini
COPY html/ /var/www/html/
COPY spool/ /srv/spool/
COPY --chmod=755 archive-spool /opt/inkwell/archive-spool
COPY --chmod=440 sudoers /etc/sudoers.d/inkwell
COPY --chmod=700 entrypoint.sh /entrypoint.sh
RUN sed -i 's/^Listen 80$/Listen 8080/' /etc/apache2/ports.conf \
  && sed -i 's/:80>/:8080>/' /etc/apache2/sites-available/000-default.conf \
  && visudo -c

EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=3s --start-period=20s --start-interval=1s \
  CMD ["curl", "-fsS", "-o", "/dev/null", "http://127.0.0.1:8080/"]
ENTRYPOINT ["/entrypoint.sh"]
