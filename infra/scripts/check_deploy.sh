#!/bin/bash
# Deploy the whole stack of compose.deploy.yaml on this machine, with an S3-compatible store in the place of R2, and check
# what would hurt: what the internet can reach, a push and a pull, the backup and its restore, and a version that does
# not start. Linux, with Docker. It removes what it makes.
#
#   infra/scripts/check_deploy.sh <image of the API>
set -euo pipefail
image=$1
source=$(git rev-parse --show-toplevel)
commit=$(git rev-parse HEAD)
scratch=$(mktemp -d)
address=172.30.0.1
export EMPIREO_ETC=$scratch/etc EMPIREO_STATE=$scratch/state EMPIREO_REPO=$scratch/repo EMPIREO_ADDRESS=$address
export EMPIREO_PACKAGE=localhost:55555/empireo-api COMPOSE_PROJECT_NAME=empireo-check
export EMPIREO_HTTP_PORT=58080 EMPIREO_HTTPS_PORT=58443 EMPIREO_WAIT=45
store=chrislusf/seaweedfs:4.60@sha256:0a796e4ce986c7ebe3993de8b356ef5c702fe113f18ce999b82f872170e98bae
ctl() { "$EMPIREO_REPO/infra/deploy/ctl.sh" "$@"; }
compose() {
  (set -a; . "$EMPIREO_ETC/deploy.env"; export EMPIREO_IMAGE=$EMPIREO_PACKAGE@$digest
   docker compose --env-file "$EMPIREO_ETC/deploy.env" -f "$EMPIREO_REPO/infra/compose.deploy.yaml" "$@")
}
step() { echo; echo "== $*"; }
# invoked by the trap
# shellcheck disable=SC2329
clean() {
  code=$?
  [ "$code" -eq 0 ] || compose logs --tail 60 --no-color 2>/dev/null || true
  [ ! -f "$EMPIREO_ETC/deploy.env" ] || compose --profile "*" down --volumes --timeout 2 >/dev/null 2>&1 || true
  docker rm -f empireo-check-s3 empireo-check-images >/dev/null 2>&1 || true
  rm -rf "$scratch"
  exit "$code"
}
digest=sha256:none
trap clean EXIT

step "a machine as setup-server.sh leaves it"
mkdir -p "$EMPIREO_ETC" "$EMPIREO_STATE"
git clone --quiet "$source" "$EMPIREO_REPO"
git -C "$EMPIREO_REPO" checkout --quiet --detach "$commit"
git init --quiet --bare "$scratch/origin"
git -C "$EMPIREO_REPO" remote set-url origin "$scratch/origin"
git -C "$EMPIREO_REPO" push --quiet origin "$commit:refs/heads/development"
hook=$(openssl rand -hex 32)
s3=http://$address:59000
cat >"$EMPIREO_ETC/deploy.env" <<CONF
EMPIREO_ENVIRONMENT=staging
EMPIREO_BRANCH=development
EMPIREO_API_HOST=api.empireo.localhost
EMPIREO_REGISTRY_HOST=registry.empireo.localhost
COMPOSE_PROFILES=postgres
EMPIREO_CADDY_OPTIONS=local_certs
CONF
cat >"$EMPIREO_ETC/secrets.env" <<CONF
EMPIREO_DATABASE_URL=postgresql+asyncpg://empireo:check@postgres:5432/empireo
EMPIREO_REGISTRY_HOOK_SECRET=$hook
EMPIREO_CREDENTIAL_KEY=$(openssl rand -base64 32 | tr '+/' '-_')
EMPIREO_MEDIA_ENDPOINT=$s3
EMPIREO_MEDIA_ACCESS_KEY=check
EMPIREO_MEDIA_SECRET_KEY=check-check
CONF
printf 'POSTGRES_USER=empireo\nPOSTGRES_DB=empireo\nPOSTGRES_PASSWORD=check\n' >"$EMPIREO_ETC/postgres.env"
cat >"$EMPIREO_ETC/registry.env" <<CONF
EMPIREO_REGISTRY_HOOK_SECRET=$hook
REGISTRY_STORAGE_S3_REGIONENDPOINT=$s3
REGISTRY_STORAGE_S3_SECURE=false
REGISTRY_STORAGE_S3_BUCKET=registry
REGISTRY_STORAGE_S3_ACCESSKEY=check
REGISTRY_STORAGE_S3_SECRETKEY=check-check
CONF
{
  echo "EMPIREO_BACKUP_DATABASE_URL=postgresql://empireo:check@postgres:5432/empireo"
  echo "EMPIREO_RESTORE_DATABASE_URL=postgresql://empireo:check@postgres:5432/restored"
  printf 'EMPIREO_REGISTRY_BUCKET=registry\nEMPIREO_MEDIA_BUCKET=empireo-media-staging\n'
  printf 'EMPIREO_BACKUP_BUCKET=backup\nEMPIREO_RESTORE_BUCKET=restored\n'
  for remote in LIVE BACKUP INTO; do
    printf 'RCLONE_CONFIG_%s_TYPE=s3\nRCLONE_CONFIG_%s_PROVIDER=SeaweedFS\nRCLONE_CONFIG_%s_REGION=auto\n' $remote $remote $remote
    printf 'RCLONE_CONFIG_%s_ENDPOINT=%s\nRCLONE_CONFIG_%s_ACCESS_KEY_ID=check\n' $remote "$s3" $remote
    printf 'RCLONE_CONFIG_%s_SECRET_ACCESS_KEY=check-check\n' $remote
  done
} >"$EMPIREO_ETC/backup.env"
cat >"$scratch/s3.json" <<CONF
{"identities": [{"name": "check", "credentials": [{"accessKey": "check", "secretKey": "check-check"}],
  "actions": ["Admin", "Read", "Write", "List", "Tagging"]}]}
CONF
docker run -d --name empireo-check-s3 -p 59000:8333 -v "$scratch/s3.json:/s3.json:ro" "$store" \
  server -s3 -s3.config=/s3.json -dir=/data -master.volumeSizeLimitMB=64 -volume.max=0 >/dev/null
docker build --quiet -t empireo-check-rclone "$EMPIREO_REPO/infra/backup" >/dev/null
# the stack's network does not exist yet, so the store is asked by its own address
store_at=http://$(docker inspect empireo-check-s3 --format '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}'):8333
for bucket in registry empireo-media-staging backup restored; do
  for try in $(seq 40); do
    docker run --rm --env-file "$EMPIREO_ETC/backup.env" -e RCLONE_CONFIG_INTO_ENDPOINT="$store_at" empireo-check-rclone \
      rclone mkdir "into:$bucket" --retries 1 2>"$scratch/store.log" && break
    [ "$try" -lt 40 ] || { cat "$scratch/store.log" >&2; exit 1; }
    sleep 1
  done
done
docker run -d --name empireo-check-images -p 127.0.0.1:55555:5000 registry:3 >/dev/null
publish() {
  docker tag "$1" "$EMPIREO_PACKAGE:$2"
  for _ in $(seq 10); do docker push --quiet "$EMPIREO_PACKAGE:$2" >/dev/null 2>&1 && break; sleep 1; done
  docker image inspect "$EMPIREO_PACKAGE:$2" --format '{{range .RepoDigests}}{{println .}}{{end}}' | sed -n "s|^$EMPIREO_PACKAGE@||p" | head -n 1
}
digest=$(publish "$image" good)
# the certificates come from Caddy's own authority: who checks them is the client of a real machine, not this
printf 'insecure\n' >"$scratch/.curlrc"
export CURL_HOME=$scratch

step "the first deployment"
ctl deploy "$commit" "$digest" </dev/null
[ "$(ctl current)" = "$commit" ]
ctl status

step "what the internet reaches"
code() { curl -s -o /dev/null -w '%{http_code}' --path-as-is --resolve "$1:58443:$address" "https://$1:58443$2" "${@:3}"; }
api=api.empireo.localhost registry=registry.empireo.localhost
expect() { [ "$1" = "$2" ] || { echo "expected $1, got $2: $3" >&2; exit 1; }; }
for path in /internal/oci/authorize /hooks/registry "/hooks/registry/pause?do=start&holder=x" /docs /openapi.json \
  /api/../internal/oci/authorize /api/..%2finternal/oci/authorize //internal/oci/authorize /API/../hooks/registry; do
  expect 404 "$(code $api "$path" -X POST)" "POST $path"
  expect 404 "$(code $api "$path")" "GET $path"
done
expect 200 "$(code $api /health/ready)" ready
expect 200 "$(code $api /v2/jwks)" jwks
expect 401 "$(code $registry /v2/)" "the registry without a token"
expect 404 "$(code $registry /internal/oci/authorize)" "the other host"

step "a push, and a pull that goes to the bucket"
compose exec -T api python - <"$EMPIREO_REPO/infra/scripts/check_push.py"
query() { compose exec -T postgres psql -U empireo -d "$1" -Atc "$2" </dev/null; }
told="select count(*) from registry_events where repository like '%check/brain'"
for _ in $(seq 20); do [ "$(query empireo "$told")" -gt 0 ] && break; sleep 0.5; done
[ "$(query empireo "$told")" -gt 0 ] || { echo "the registry did not tell the API" >&2; exit 1; }

step "a backup, another one that copies nothing, and a restore"
compose build --quiet backup
held() { compose run --rm -T backup rclone lsf "$1" --recursive --files-only </dev/null | sort; }
dated() { compose run --rm -T backup rclone lsl backup:backup/blobs --use-server-modtime </dev/null | sort; }
compose run --rm -T backup backup.sh </dev/null
dated >"$scratch/dated"
expect 3 "$(wc -l <"$scratch/dated" | tr -d ' ')" "blobs in the backup"
compose run --rm -T backup backup.sh </dev/null
dated | diff "$scratch/dated" -
query postgres "create database restored" >/dev/null
compose run --rm -T backup restore.sh </dev/null
diff <(held live:registry | grep -v /_uploads/) <(held into:restored)
expect "$(query empireo "$told")" "$(query restored "$told")" "rows restored"
if compose run --rm -T backup restore.sh </dev/null 2>/dev/null; then echo "it restored over something" >&2; exit 1; fi

step "the collection, which only says"
compose run --rm -T --entrypoint /collect.sh registry-collect </dev/null

step "a version that does not start"
git -C "$EMPIREO_REPO" -c user.name=check -c user.email=check@localhost commit --quiet --allow-empty -m broken
broken=$(git -C "$EMPIREO_REPO" rev-parse HEAD)
if ctl deploy "$broken" "$digest" </dev/null 2>/dev/null; then echo "a commit that is in no branch was deployed" >&2; exit 1; fi
git -C "$EMPIREO_REPO" push --quiet origin "$broken:refs/heads/development"
docker build --quiet -t empireo-check-broken - >/dev/null <<CONF
FROM $image
RUN printf '#!/bin/sh\nexit 1\n' >/workspace/empireo/.venv/bin/empireo-api
CONF
bad=$(publish empireo-check-broken bad)
if ctl deploy "$broken" "$bad" </dev/null >"$scratch/broken.log" 2>&1; then echo "a broken version was accepted" >&2; exit 1; fi
grep "was not deployed" "$scratch/broken.log"
expect "$commit" "$(ctl current)" "what runs"
ctl status

step "the next one, and back"
ctl deploy "$broken" "$digest" </dev/null
expect "$broken" "$(ctl current)" "what runs"
ctl rollback
expect "$commit" "$(ctl current)" "what runs"
# shellcheck disable=SC2016 # it must not be expanded, here or there
for words in "deploy x; id" "deploy" "shell" '$(id)' "status now"; do
  if ctl "$words" >/dev/null 2>&1; then echo "accepted: $words" >&2; exit 1; fi
done
echo; echo "the deployment works"
