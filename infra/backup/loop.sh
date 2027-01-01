#!/bin/sh
# One backup a day at EMPIREO_BACKUP_HOUR (UTC). After a failure it tries again in half an hour.
set -eu
hour=${EMPIREO_BACKUP_HOUR:-5}
while :; do
  now=$(date -u +%s)
  sleep $(((hour * 3600 - now % 86400 + 86400) % 86400))
  until backup.sh; do sleep 1800; done
  # not twice in the same second of the same hour
  sleep 60
done
