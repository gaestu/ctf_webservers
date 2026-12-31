#!/bin/bash
# Places flags and credentials, then starts Apache without them in its environment.
set -euo pipefail

echo "operator:$OPERATOR_PASSWORD" | chpasswd

cat > /etc/inkwell/press.ini <<EOF
; Connection to the press room
queue = "Heidelberg 2"
host = localhost
user = operator
password = $OPERATOR_PASSWORD
EOF
chmod 640 /etc/inkwell/press.ini
chgrp www-data /etc/inkwell/press.ini

umask 077
echo "$FLAG_ROOT" > /root/root.txt
echo "$FLAG_USER" > /tmp/user.txt
install -o operator -g operator -m 400 /tmp/user.txt /home/operator/user.txt
rm /tmp/user.txt
umask 022

unset FLAG_USER FLAG_ROOT OPERATOR_PASSWORD
exec apache2-foreground
