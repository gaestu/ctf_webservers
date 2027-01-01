FROM postgres:17-alpine
RUN apk add --no-cache python3
WORKDIR /app
COPY *.py ./
RUN install -d -o nobody -g nobody /evidence /plan
# The same user as in "report", which shares a volume with this service.
USER nobody
HEALTHCHECK --interval=10s --timeout=3s --start-period=180s --start-interval=1s CMD ["test", "-f", "/tmp/ready"]
ENTRYPOINT []
CMD ["python3", "-u", "main.py"]
