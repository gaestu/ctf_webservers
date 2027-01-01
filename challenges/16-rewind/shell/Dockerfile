FROM alpine:3.22
RUN apk add --no-cache bash coreutils file findutils gawk grep less postgresql17-client python3 sed tini ttyd
COPY profile.sh /etc/profile.d/lab.sh
# A read-only account for everyone, so the password is not a secret.
ENV PGHOST=postgres PGDATABASE=club PGUSER=auditor PGPASSWORD=read-the-books
USER guest
EXPOSE 7681
HEALTHCHECK --interval=10s --timeout=3s --start-period=20s --start-interval=1s \
  CMD ["wget", "-q", "-O", "/dev/null", "http://127.0.0.1:7681/shell/"]
ENTRYPOINT ["tini", "--"]
CMD ["ttyd", "--port=7681", "--base-path=/shell", "--writable", "--check-origin", "--max-clients=30", \
     "--cwd=/srv/evidence", "bash", "--login"]
