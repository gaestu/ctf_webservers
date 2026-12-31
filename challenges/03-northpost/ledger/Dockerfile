FROM python:3.13-slim
WORKDIR /app
COPY ledger.py .
USER nobody
EXPOSE 9000
HEALTHCHECK --interval=10s --timeout=3s --start-period=20s --start-interval=1s \
  CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:9000/', timeout=2)"]
CMD ["python", "-u", "ledger.py"]
