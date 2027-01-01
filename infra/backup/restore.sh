#!/bin/sh
# Bring one day back, into a bucket and a database that are empty. It never writes over anything.
#
#   restore.sh [day]     a folder of daily/, or the last complete one
#
# It reads through the rclone remote `backup:` and writes through `into:` (RCLONE_CONFIG_INTO_*). The media is not brought
# back: it is a copy that the worker makes again when a brain is opened.
set -eu
: "${EMPIREO_BACKUP_BUCKET:?}" "${EMPIREO_RESTORE_BUCKET:?}" "${EMPIREO_RESTORE_DATABASE_URL:?}"
export RCLONE_S3_NO_CHECK_BUCKET=true RCLONE_FAST_LIST=true RCLONE_TRANSFERS=4 RCLONE_LOG_LEVEL=ERROR
backup="backup:$EMPIREO_BACKUP_BUCKET"
into="into:$EMPIREO_RESTORE_BUCKET/docker/registry/v2"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
trap 'exit 1' INT TERM

day=${1:-}
if [ -z "$day" ]; then
  day=$(rclone lsf "$backup/daily" --recursive --files-only --include "*/ok" | sort | tail -n 1)
  day=${day%/ok}
fi
[ -n "$day" ] || { echo "there is no complete backup" >&2; exit 1; }
rclone lsf "$backup/daily/$day/ok" >/dev/null || { echo "$day is not a complete backup" >&2; exit 1; }

held=$(rclone lsf "into:$EMPIREO_RESTORE_BUCKET" --max-depth 1)
[ -z "$held" ] || { echo "the bucket $EMPIREO_RESTORE_BUCKET is not empty: nothing was restored" >&2; exit 1; }
tables=$(psql "$EMPIREO_RESTORE_DATABASE_URL" -Atc "select count(*) from information_schema.tables where table_schema = 'public'")
[ "$tables" -eq 0 ] || { echo "the database is not empty: nothing was restored" >&2; exit 1; }

rclone copy "$backup/daily/$day" "$work/day"
gzip -dc "$work/day/blobs.txt.gz" >"$work/blobs"
if [ -s "$work/blobs" ]; then
  rclone copy "$backup/blobs" "$into/blobs" --files-from "$work/blobs" --no-traverse
fi
tar -C "$work" -xzf "$work/day/repositories.tar.gz"
rclone copy "$work/repositories" "$into/repositories"
pg_restore --no-owner --no-privileges --exit-on-error --single-transaction --dbname="$EMPIREO_RESTORE_DATABASE_URL" "$work/day/empireo.dump"
echo "restored $day: $(wc -l <"$work/blobs") blobs"
