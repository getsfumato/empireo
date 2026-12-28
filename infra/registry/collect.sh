#!/bin/sh
# Delete from the registry's storage what no tag reaches (ADR-0017, docs/registry-collection.md). Runs in a registry:3
# container that has the registry's configuration and storage.
#   collect.sh          say what would be deleted, and delete nothing
#   collect.sh --apply  pause pushes, delete, and open them again
# Pushes are refused meanwhile and reads go on. If the pause is lost the collection is stopped: a push that is not
# paused would lose its layers.
set -eu
config=${EMPIREO_REGISTRY_CONFIG:-/etc/distribution/config.yml}
collect="registry garbage-collect --delete-untagged"

# with a cache of blobs the registry accepts a manifest whose layers were just deleted, instead of refusing it
if [ -n "${REGISTRY_STORAGE_CACHE_BLOBDESCRIPTOR:-}" ] || grep -Eq '^[^#]*(blobdescriptor|layerinfo)' "$config"; then
  echo "the registry has a blob descriptor cache: remove storage.cache first (docs/registry-collection.md)" >&2
  exit 1
fi

if [ "${1:-}" != "--apply" ]; then
  said=$($collect --dry-run "$config" 2>&1) || { echo "$said" | tail -n 5 >&2; exit 1; }
  echo "$said" | grep "eligible for deletion" | grep "marked" || true
  echo "nothing was deleted: run with --apply to delete"
  exit 0
fi

: "${EMPIREO_AUTH_ORIGIN:?}" "${EMPIREO_REGISTRY_HOOK_SECRET:?}"
holder=$(head -c 16 /dev/urandom | od -An -tx1 | tr -d ' \n')
pause() {
  wget -q -T 10 -O /dev/null --header "Authorization: Bearer $EMPIREO_REGISTRY_HOOK_SECRET" --post-data "" \
    "$EMPIREO_AUTH_ORIGIN/hooks/registry/pause?do=$1&holder=$holder"
}
work=
finish() {
  code=$?
  trap - EXIT INT TERM
  if [ -n "$work" ]; then
    kill "$work" 2>/dev/null || true
    wait "$work" 2>/dev/null || true
  fi
  pause end || echo "could not end the pause: it ends by itself within two minutes" >&2
  exit "$code"
}
pause start || { echo "could not pause the pushes: nothing was deleted" >&2; exit 1; }
trap finish EXIT
trap 'exit 1' INT TERM

# what was being written when the pause began has this long to end
left=${EMPIREO_COLLECT_DRAIN:-60}
while [ "$left" -gt 0 ]; do
  step=$((left < 20 ? left : 20))
  sleep "$step"
  left=$((left - step))
  pause renew || { echo "the pause was lost: nothing was deleted" >&2; exit 1; }
done

$collect --quiet "$config" &
work=$!
beat=0
while kill -0 "$work" 2>/dev/null; do
  sleep 1
  beat=$((beat + 1))
  if [ $((beat % 20)) -eq 0 ] && ! pause renew; then
    echo "the pause was lost: the collection was stopped halfway, and the next one goes on" >&2
    exit 1
  fi
done
code=0
wait "$work" || code=$?
work=
if ! pause renew; then
  echo "the pause was lost before the end: pushes made meanwhile may lack layers, check them" >&2
  exit 1
fi
[ "$code" -eq 0 ] && echo "collected"
exit "$code"
