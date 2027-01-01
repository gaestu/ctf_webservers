# Settings for the terminal. Everyone works as the same user, so no history is
# saved, and the home directory is not writable. Idle sessions end after 30 minutes.
export HOME=/var/empty LESSHISTFILE=- TMOUT=1800 TZ=UTC
export PSQL_HISTORY=/dev/null MYSQL_HISTFILE=/dev/null REDISCLI_HISTFILE=/dev/null
# Accounts that may only read. They are not secret.
export PGHOST=postgres PGUSER=guest PGDATABASE=cellar REDISCLI_AUTH=cellar
unset HISTFILE
alias ll='ls -l'
PS1='\u@\h:\w\$ '
