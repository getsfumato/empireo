#!/bin/bash
# What a deployed machine can be asked from outside. The key that GitHub holds runs this and nothing else
# (infra/deploy/setup-server.sh), so what arrives is read as words and never as a command.
#
#   deploy <commit> <image digest>   start that version, and go back to the one before if it does not answer.
#                                    The first line of the input, if any, is a token to read the image with
#   rollback                         start the version before this one
#   current                          the commit that runs
#   status                           say how it is; fails if something needs looking at
set -euo pipefail

etc=${EMPIREO_ETC:-/etc/empireo}
state=${EMPIREO_STATE:-/var/lib/empireo}
repo=${EMPIREO_REPO:-/opt/empireo}
package=${EMPIREO_PACKAGE:-ghcr.io/getsfumato/empireo-api}

say() { echo "$*" >&2; }
fail() { say "$*"; exit 1; }

compose() { docker compose --env-file "$etc/deploy.env" -f "$repo/infra/compose.deploy.yaml" "$@"; }

render() {
  # the key of the registry's tokens, once; then its configuration, with the one secret it cannot take from outside
  if [ ! -f "$etc/token.key" ]; then
    local kid
    kid=$(sed -n 's/^EMPIREO_TOKEN_KID=//p' "$repo/infra/deploy/$EMPIREO_ENVIRONMENT.env")
    docker run --rm -i -v "$etc:/out" "$1" python - --out /out --kid "$kid" <"$repo/infra/scripts/gen-dev-keys.py" >/dev/null
  fi
  local secret
  secret=$(sed -n 's/^EMPIREO_REGISTRY_HOOK_SECRET=//p' "$etc/registry.env")
  [[ $secret =~ ^[0-9a-f]{64}$ ]] || fail "EMPIREO_REGISTRY_HOOK_SECRET of registry.env is missing"
  local text
  text=$(<"$repo/infra/registry/config.deploy.yml")
  (umask 077; printf '%s\n' "${text//@@EMPIREO_REGISTRY_HOOK_SECRET@@/$secret}" >"$etc/registry.yml.new")
  # written in place: a container holds the file, not its name
  touch "$etc/registry.yml" && chmod 600 "$etc/registry.yml"
  cat "$etc/registry.yml.new" >"$etc/registry.yml" && rm "$etc/registry.yml.new"
}

answers() {
  # through the same door as everybody, without depending on the DNS
  local port=${EMPIREO_HTTPS_PORT:-443} tries=${EMPIREO_TRIES:-30} address=${EMPIREO_ADDRESS:-127.0.0.1} code
  local -a to=(-s -o /dev/null -w '%{http_code}' -m 5)
  for _ in $(seq "$tries"); do
    code=$(curl "${to[@]}" --resolve "$EMPIREO_API_HOST:$port:$address" "https://$EMPIREO_API_HOST:$port/health/ready" || true)
    if [ "$code" = 200 ]; then
      code=$(curl "${to[@]}" --resolve "$EMPIREO_REGISTRY_HOST:$port:$address" "https://$EMPIREO_REGISTRY_HOST:$port/v2/" || true)
      [ "$code" = 401 ] && return 0
    fi
    sleep 2
  done
  say "it does not answer: the last code was $code"
  return 1
}

start() {
  local commit=$1
  export EMPIREO_IMAGE=$2
  git -C "$repo" checkout --quiet --detach "$commit" || return 1
  render "$EMPIREO_IMAGE" || return 1
  # a container is not remade because a file it mounts changed: this makes the ones that read one
  EMPIREO_CONFIG_HASH=$(cat "$repo"/infra/caddy/* "$repo/infra/registry/proxy.conf.template" "$etc/registry.yml" | sha256sum | cut -c1-16)
  export EMPIREO_CONFIG_HASH
  case ",${COMPOSE_PROFILES:-}," in *,backup,*) compose build --quiet backup || return 1 ;; esac
  case ",${COMPOSE_PROFILES:-}," in *,postgres,*) compose up -d --wait postgres || return 1 ;; esac
  compose run --rm -T migrate </dev/null || return 1
  compose up -d --wait --wait-timeout "${EMPIREO_WAIT:-180}" --remove-orphans || return 1
  answers
}

forget() {
  # older versions of this image and of no other, but for the one that runs and the one before
  local keep ref
  keep="$1 $(cat "$state/previous" 2>/dev/null || true)"
  while read -r ref; do
    [[ " $keep " == *" $ref "* ]] || docker image rm "$ref" >/dev/null 2>&1 || true
  done < <(docker image ls --digests --format '{{.Repository}}@{{.Digest}}' "$package" | grep '@sha256:' || true)
}

deploy() {
  local commit=$1 digest=$2 image before=""
  [[ $commit =~ ^[0-9a-f]{40}$ ]] || fail "not a commit"
  [[ $digest =~ ^sha256:[0-9a-f]{64}$ ]] || fail "not a digest"
  image=$package@$digest
  git -C "$repo" fetch --quiet origin "$EMPIREO_BRANCH"
  git -C "$repo" merge-base --is-ancestor "$commit" FETCH_HEAD || fail "$commit is not in $EMPIREO_BRANCH"
  if ! docker image inspect "$image" >/dev/null 2>&1; then
    local token=""
    read -r -t 10 token || true
    DOCKER_CONFIG=$(mktemp -d)
    export DOCKER_CONFIG
    # the folder holds a credential: it goes however this ends
    trap 'rm -rf "$DOCKER_CONFIG"' EXIT
    [ -z "$token" ] || docker login "${package%%/*}" -u token --password-stdin <<<"$token" >/dev/null 2>&1
    docker pull --quiet "$image" >/dev/null
  fi
  [ ! -f "$state/current" ] || before=$(<"$state/current")
  if start "$commit" "$image"; then
    if [ "$before" != "$commit $image" ]; then
      [ -z "$before" ] || echo "$before" >"$state/previous"
      echo "$commit $image" >"$state/current"
    fi
    forget "$commit $image"
    say "running $commit"
    return 0
  fi
  compose logs --tail 40 --no-color api worker registry registry-proxy >&2 || true
  [ -n "$before" ] || fail "$commit does not start, and there is no version before it"
  say "$commit does not start: going back to ${before%% *}"
  # shellcheck disable=SC2086 # two words
  start $before || fail "and the version before does not start either"
  fail "$commit was not deployed: ${before%% *} is running"
}

rollback() {
  [ -f "$state/previous" ] || fail "there is no version before this one"
  local previous current
  previous=$(<"$state/previous") current=$(<"$state/current")
  # shellcheck disable=SC2086 # two words
  start $previous || fail "the version before does not start"
  echo "$previous" >"$state/current"
  echo "$current" >"$state/previous"
  say "running ${previous%% *}"
}

status() {
  local bad=0 used last age
  echo "commit $(cut -d' ' -f1 "$state/current" 2>/dev/null || echo none)"
  while read -r name health; do
    case $health in
      *unhealthy* | *Restarting* | Exited*) echo "$name: $health"; bad=1 ;;
    esac
  done < <(compose ps --all --format '{{.Service}} {{.Status}}')
  EMPIREO_TRIES=3 answers && echo "answers" || bad=1
  used=$(df --output=pcent "$state" | tail -n 1 | tr -dc 0-9)
  echo "disk $used%"
  [ "$used" -lt 80 ] || bad=1
  case ",${COMPOSE_PROFILES:-}," in *,backup,*)
    last=$(compose exec -T backup cat /state/last-ok </dev/null 2>/dev/null || echo 0)
    age=$((($(date +%s) - last) / 3600))
    if [ "$last" = 0 ]; then echo "no backup yet"; bad=1; else echo "backup $age hours ago"; fi
    [ "$age" -lt 30 ] || bad=1
    ;;
  esac
  return $bad
}

main() {
  [ -f "$etc/deploy.env" ] || fail "this machine is not set up"
  set -a
  # shellcheck source=/dev/null
  . "$etc/deploy.env"
  set +a
  # compose needs a value for these even to list what runs
  export EMPIREO_IMAGE=${EMPIREO_IMAGE:-none}
  local -a words
  read -r -a words <<<"$*"
  if [ "${words[0]:-}" = deploy ] || [ "${words[0]:-}" = rollback ]; then
    exec 9>"$state/lock"
    flock -n 9 || fail "another deployment is running"
  fi
  case "${words[0]:-}:${#words[@]}" in
    deploy:3) deploy "${words[1]}" "${words[2]}" ;;
    rollback:1) rollback ;;
    current:1) cut -d' ' -f1 "$state/current" 2>/dev/null || echo none ;;
    status:1) status ;;
    *) fail "deploy <commit> <digest> | rollback | current | status" ;;
  esac
}

# in a function and with its own exit: deploying replaces this very file
main "$@"
exit
