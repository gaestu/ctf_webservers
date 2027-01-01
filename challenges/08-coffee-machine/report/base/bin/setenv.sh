#!/bin/sh
CATALINA_PID="$CATALINA_BASE/temp/tomcat.pid"
CATALINA_OPTS="$CATALINA_OPTS -Xms256m -Xmx1024m -Dhttp.proxied.port=@option@"
