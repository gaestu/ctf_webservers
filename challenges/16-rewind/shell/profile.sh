# Settings for the terminal. Everyone works as the same user, so no history is
# saved, and HOME is not writable: a start file there would run for everyone.
# Idle sessions end after 30 minutes.
export HOME=/var/empty LESSHISTFILE=- PSQL_HISTORY=/dev/null PYTHON_HISTORY=/dev/null TMOUT=1800 TZ=UTC
unset HISTFILE
alias ll='ls -l'
PS1='\u@\h:\w\$ '
