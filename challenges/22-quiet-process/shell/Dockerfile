FROM alpine:3.22 AS build
RUN apk add --no-cache gcc musl-dev
COPY helper.c programs.txt /src/
RUN gcc -Os -static -s -Wall -o /src/helper /src/helper.c \
  && mkdir /out && while read -r name; do cp /src/helper "/out/$name"; done < /src/programs.txt

FROM alpine:3.22
RUN apk add --no-cache bash coreutils curl file findutils gawk grep less nginx procps-ng python3 sed ttyd
COPY --from=build /out /usr/lib/news
COPY nginx.conf /etc/nginx/news.conf
COPY profile.sh /etc/profile.d/lab.sh
COPY --chmod=700 supervisor.py /usr/local/sbin/supervisor.py
# BusyBox contains lsof and netstat, which are left out on purpose.
RUN ["/bin/bash", "-c", "find / -xdev -lname '*busybox*' -delete; rm /bin/busybox; ln -s bash /bin/sh"]
EXPOSE 7681
HEALTHCHECK --interval=10s --timeout=3s --start-period=20s --start-interval=1s \
  CMD ["curl", "-sf", "-o", "/dev/null", "http://127.0.0.1:7681/shell/"]
# The supervisor starts everything else as the user guest.
CMD ["python3", "-I", "/usr/local/sbin/supervisor.py"]
