FROM alpine:3.22
RUN apk add --no-cache bash coreutils file findutils gawk grep jq less mariadb-client postgresql17-client redis sed \
  tini ttyd
COPY client.cnf /etc/my.cnf.d/lab.cnf
COPY --chmod=755 redis-cli /usr/local/bin/redis-cli
COPY profile.sh /etc/profile.d/lab.sh
USER guest
EXPOSE 7681
HEALTHCHECK --interval=10s --timeout=3s --start-period=20s --start-interval=1s \
  CMD ["wget", "-q", "-O", "/dev/null", "http://127.0.0.1:7681/shell/"]
ENTRYPOINT ["tini", "--"]
CMD ["ttyd", "--port=7681", "--base-path=/shell", "--writable", "--check-origin", "--max-clients=30", \
     "--cwd=/tmp", "bash", "--login"]
