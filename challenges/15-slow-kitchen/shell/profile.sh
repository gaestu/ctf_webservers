# Settings for the terminal. Everyone works as the same user, so no history is
# saved, and the home directory is not writable. Idle sessions end after 30 minutes.
export HOME=/var/empty LESSHISTFILE=- MYSQL_HISTFILE=/dev/null TMOUT=1800 TZ=UTC
unset HISTFILE
alias ll='ls -l'
PS1='\u@\h:\w\$ '
