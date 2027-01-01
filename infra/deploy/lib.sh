# For the scripts that set up a service. Each says what it would do, and does it only with --apply.
# shellcheck shell=bash
set -euo pipefail
apply=""
for word in "$@"; do [ "$word" = --apply ] && apply=yes; done
say() { echo "$*" >&2; }
# run a command that changes something, or show it
run() {
  if [ -n "$apply" ]; then
    "$@"
  else
    printf '  would run:' >&2
    printf ' %q' "$@" >&2
    echo >&2
  fi
}
need() { command -v "$1" >/dev/null || { say "$1 is not installed: $2"; exit 1; }; }
domain=empireo.studio
# the name of an environment in front of the domain
host_of() { case $1 in production) echo "$domain" ;; staging) echo "staging.$domain" ;; *) say "production or staging"; return 1 ;; esac; }
