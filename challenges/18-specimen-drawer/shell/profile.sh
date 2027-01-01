# Settings for the terminal. Everyone works as the same user, so no history is
# saved. Idle sessions end after 30 minutes.
# mongosh needs a home directory and runs the start file it finds there, so
# every session gets its own.
HOME="$(mktemp -d /tmp/home.XXXXXX)"
trap 'rm -rf "$HOME"' EXIT
export HOME LESSHISTFILE=- TMOUT=1800 TZ=UTC LANG=C.UTF-8
unset HISTFILE
alias ll='ls -l'
PS1='\u@\h:\w\$ '
