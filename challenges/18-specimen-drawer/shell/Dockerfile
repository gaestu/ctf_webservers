# The image of the server contains mongosh and shares its layers.
FROM mongo:8.0
RUN apt-get update && apt-get install -y --no-install-recommends jq less tini ttyd wget \
  && rm -rf /var/lib/apt/lists/* && useradd --no-create-home guest
COPY mongosh.conf /etc/mongosh.conf
COPY --chmod=755 mongosh /usr/local/bin/mongosh
COPY profile.sh /etc/profile.d/lab.sh
USER guest
EXPOSE 7681
HEALTHCHECK --interval=10s --timeout=3s --start-period=20s --start-interval=1s \
  CMD ["wget", "-q", "-O", "/dev/null", "http://127.0.0.1:7681/shell/"]
ENTRYPOINT ["tini", "--"]
CMD ["ttyd", "--port=7681", "--base-path=/shell", "--writable", "--check-origin", "--max-clients=15", \
     "--cwd=/tmp", "bash", "--login"]
