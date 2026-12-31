FROM python:3.13-slim
WORKDIR /app
RUN pip install --no-cache-dir "flask>=3.1,<4" "gunicorn>=23,<27" "pyjwt>=2.10,<3" "requests>=2.32,<3"
COPY . .
USER nobody
EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=3s --start-period=20s --start-interval=1s \
  CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8080/healthz', timeout=2)"]
CMD ["gunicorn", "--bind=0.0.0.0:8080", "--workers=1", "--threads=8", "--worker-tmp=/dev/shm", "app:app"]
