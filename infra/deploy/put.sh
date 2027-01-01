#!/bin/bash
# Write settings into a file of /etc/empireo without showing them: they are read from the input, and never are arguments.
#
#   infra/deploy/put.sh ops@<ip> secrets.env <<<'EMPIREO_CLERK_SECRET_KEY=sk_live_...'
#   some-command | infra/deploy/put.sh ops@<ip> secrets.env
#
# One NAME=value per line. A name that is there is replaced. They take effect with the next deployment.
set -euo pipefail
to=$1 file=$2
case $file in secrets.env | registry.env | backup.env | deploy.env | postgres.env) ;; *) echo "unknown file: $file" >&2; exit 1 ;; esac
# the program travels as an argument and the secrets through the input
program='
import os, re, sys
path = "/etc/empireo/" + sys.argv[1]
new = {}
for line in sys.stdin.read().splitlines():
    if line.strip():
        name, eq, value = line.partition("=")
        if not eq or not re.fullmatch(r"[A-Z][A-Z0-9_]*", name) or not value.strip():
            sys.exit("every line has to be NAME=value, with a value")
        new[name] = value.strip()
if not new:
    sys.exit("nothing to write")
kept = [l for l in open(path).read().splitlines() if l.partition("=")[0] not in new]
tmp = path + ".new"
with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as out:
    out.write("\n".join([*kept, *(f"{n}={v}" for n, v in new.items())]) + "\n")
os.replace(tmp, path)
print(sys.argv[1] + ": " + ", ".join(sorted(new)))
'
# shellcheck disable=SC2029 # quoted here, run there
ssh "$to" "sudo python3 -c $(printf %q "$program") $file"
