FROM nginx:1.28-alpine
COPY nginx.conf /etc/nginx/nginx.conf
USER nginx
EXPOSE 443
HEALTHCHECK --interval=10s --timeout=3s --start-period=20s --start-interval=1s \
  CMD ["wget", "-q", "-O", "/dev/null", "http://127.0.0.1:8080/healthz"]
ENTRYPOINT ["nginx", "-g", "daemon off;"]
