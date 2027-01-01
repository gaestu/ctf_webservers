# Only the program that reads binary logs, without the server.
FROM alpine:3.22 AS mariadb
RUN apk add --no-cache mariadb

FROM alpine:3.22
RUN apk add --no-cache bash coreutils file findutils gawk grep less libstdc++ pcre2 python3 sed tini ttyd xxd
COPY --from=mariadb /usr/bin/mariadb-binlog /usr/bin/
COPY profile.sh /etc/profile.d/lab.sh
RUN ln -s mariadb-binlog /usr/bin/mysqlbinlog && mariadb-binlog --version
USER guest
EXPOSE 7681
HEALTHCHECK --interval=10s --timeout=3s --start-period=20s --start-interval=1s \
  CMD ["wget", "-q", "-O", "/dev/null", "http://127.0.0.1:7681/shell/"]
ENTRYPOINT ["tini", "--"]
CMD ["ttyd", "--port=7681", "--base-path=/shell", "--writable", "--check-origin", "--max-clients=30", \
     "--cwd=/srv/evidence", "bash", "--login"]
