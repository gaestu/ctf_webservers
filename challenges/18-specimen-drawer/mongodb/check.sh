#!/bin/bash
# Health check. The temporary server during the first start only listens on
# 127.0.0.1, so this asks for the address of the container.
exec 3<> "/dev/tcp/$HOSTNAME/27017"
