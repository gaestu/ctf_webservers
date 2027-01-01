# Settings for the terminal. Everyone works as the same user, so no history is
# saved. Idle sessions end after 30 minutes.
export HOME=/tmp LESSHISTFILE=- TMOUT=1800 TZ=UTC
unset HISTFILE
alias ll='ls -l'
PS1='\u@\h:\w\$ '
