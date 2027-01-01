#!/bin/sh
# Copy the database, the registry and the media to the locked bucket (ADR-0009, docs/deploy.md).
#
#   blobs/, media/      each object once: their names are their digests and they never change
#   daily/<time>/       what does change: the dump of the database, the registry's tags and links, and the list of what
#                       the stores held that day. `ok` is written last: without it the day is not complete
#
# The bucket refuses to delete or overwrite anything younger than 30 days. An object is deleted here when it is older than
# that and no day that is kept lists it.
#
# It reads through the rclone remote `live:` and writes through `backup:` (RCLONE_CONFIG_LIVE_*, RCLONE_CONFIG_BACKUP_*).
set -eu
: "${EMPIREO_BACKUP_DATABASE_URL:?}" "${EMPIREO_REGISTRY_BUCKET:?}" "${EMPIREO_MEDIA_BUCKET:?}" "${EMPIREO_BACKUP_BUCKET:?}"
keep_days=${EMPIREO_BACKUP_KEEP_DAYS:-31}
export RCLONE_S3_NO_CHECK_BUCKET=true RCLONE_FAST_LIST=true RCLONE_TRANSFERS=4 RCLONE_RETRIES=3 RCLONE_LOG_LEVEL=ERROR
registry="live:$EMPIREO_REGISTRY_BUCKET/docker/registry/v2"
media="live:$EMPIREO_MEDIA_BUCKET"
backup="backup:$EMPIREO_BACKUP_BUCKET"
now=$(date -u +%Y%m%dT%H%M%SZ)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
trap 'exit 1' INT TERM
mkdir -p "$work/day" "$work/tree/repositories"

# A bucket that cannot be read is an error. One with nothing in that folder yet is not.
files() {
  rclone lsf "$1" --recursive --files-only >"$2" || [ $? -eq 3 ]
}
rclone lsf "live:$EMPIREO_REGISTRY_BUCKET" --max-depth 1 >/dev/null
rclone lsf "$media" --max-depth 1 >/dev/null

pg_dump --format=custom --no-owner --no-privileges --file="$work/day/empireo.dump" "$EMPIREO_BACKUP_DATABASE_URL"

# The links go before the blobs they name: what they point to was already there.
rclone copy "$registry/repositories" "$work/tree/repositories" --exclude "_uploads/**" --exclude "**/_uploads/**" || [ $? -eq 3 ]
tar -C "$work/tree" -czf "$work/day/repositories.tar.gz" repositories

for store in blobs media; do
  [ "$store" = blobs ] && from="$registry/blobs" || from="$media"
  files "$from" "$work/$store.live"
  sort -o "$work/$store.live" "$work/$store.live"
  files "$backup/$store" "$work/$store.had"
  sort -o "$work/$store.had" "$work/$store.had"
  comm -23 "$work/$store.live" "$work/$store.had" >"$work/$store.new"
  if [ -s "$work/$store.new" ]; then
    rclone copy "$from" "$backup/$store" --files-from "$work/$store.new" --no-traverse
  fi
  files "$backup/$store" "$work/$store.kept"
  sort -o "$work/$store.kept" "$work/$store.kept"
  missing=$(comm -23 "$work/$store.live" "$work/$store.kept" | wc -l)
  [ "$missing" -eq 0 ] || { echo "$missing objects of $store were not copied" >&2; exit 1; }
  gzip -c "$work/$store.live" >"$work/day/$store.txt.gz"
done

# Every manifest that the links name is in the backup: if not, this day would not restore.
find "$work/tree/repositories" -path "*/_manifests/revisions/sha256/*/link" |
  sed -E 's|.*/sha256/(..)([0-9a-f]{62})/link|sha256/\1/\1\2/data|' | sort -u >"$work/manifests"
missing=$(comm -23 "$work/manifests" "$work/blobs.kept" | wc -l)
[ "$missing" -eq 0 ] || { echo "$missing manifests have a link and no blob" >&2; exit 1; }

rclone copy "$work/day" "$backup/daily/$now"
date -u +%s >"$work/ok"
rclone copyto "$work/ok" "$backup/daily/$now/ok"
echo "backup $now: $(wc -l <"$work/blobs.live") blobs, $(wc -l <"$work/media.live") media"

# Days past their time, and then what no day lists.
cutoff=$(date -u -d "@$(($(date -u +%s) - keep_days * 86400))" +%Y%m%dT%H%M%SZ)
rclone lsf "$backup/daily" --dirs-only | tr -d / | sort >"$work/days"
while read -r day; do
  if expr "$day" \< "$cutoff" >/dev/null; then
    rclone purge "$backup/daily/$day"
  else
    echo "$day" >>"$work/days.kept"
  fi
done <"$work/days"
for store in blobs media; do
  : >"$work/$store.listed"
  while read -r day; do
    # a day that was interrupted has no lists, and nothing that only it held was ever complete
    rclone lsf "$backup/daily/$day/ok" >/dev/null 2>&1 || continue
    rclone cat "$backup/daily/$day/$store.txt.gz" >"$work/list.gz"
    gzip -dc "$work/list.gz" >>"$work/$store.listed"
  done <"$work/days.kept"
  sort -u -o "$work/$store.listed" "$work/$store.listed"
  comm -13 "$work/$store.listed" "$work/$store.kept" >"$work/$store.drop"
  drop=$(wc -l <"$work/$store.drop")
  [ "$drop" -eq 0 ] && continue
  # by when it was copied here, not by the date it brought
  rclone delete "$backup/$store" --files-from "$work/$store.drop" --min-age "${keep_days}d" --use-server-modtime
  echo "backup $now: $drop objects of $store are in no day that is kept: the ones older than $keep_days days were deleted"
done
mkdir -p /state
cp "$work/ok" /state/last-ok
