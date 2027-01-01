#!/bin/bash
# The buckets. Needs R2 active in the Cloudflare account and `npx wrangler login`.
#
#   infra/deploy/r2.sh [--apply]
#
# The keys are made by hand at dash.cloudflare.com > R2 > API tokens, one for each line, limited to its buckets:
#   registry-<env>   read and write   empireo-registry-<env>                         registry.env
#   media-<env>      read and write   empireo-media-<env>                            secrets.env
#   backup-read      read only        empireo-registry-prod, empireo-media-prod      backup.env, LIVE
#   backup-write     read and write   empireo-backup-prod                            backup.env, BACKUP
# shellcheck source=infra/deploy/lib.sh
. "$(dirname "$0")/lib.sh"
need npx "install Node"
wrangler() { npx --yes wrangler@4 "$@"; }
have=""
# asking opens the browser when there is no session, so a simulation does not ask
if [ -n "$apply" ]; then
  have=$(wrangler r2 bucket list | sed -n 's/^name: *//p') || { say "wrangler cannot list the buckets"; exit 1; }
fi
make() {
  if grep -qx "$1" <<<"$have"; then say "$1 is there"; return 1; fi
  say "$1"
  run wrangler r2 bucket create "$1" --location enam
}
for environment in prod staging; do
  if make "empireo-registry-$environment"; then
    # what an interrupted push left
    run wrangler r2 bucket lifecycle add "empireo-registry-$environment" unfinished "" --abort-multipart-days 7 --force
  fi
  make "empireo-media-$environment" || true
done
if make empireo-backup-prod; then
  run wrangler r2 bucket lock add empireo-backup-prod thirty-days "" --retention-days 30 --force
fi
