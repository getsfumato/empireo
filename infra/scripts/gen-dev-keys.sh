#!/bin/sh
# Thin wrapper so the README can say one command. Needs `uv`.
set -e
exec uv run --quiet --script "$(dirname "$0")/gen-dev-keys.py" "$@"
