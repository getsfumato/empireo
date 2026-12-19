#!/bin/sh
# Build the stack from tracked sources, isolated from developer databases and keys.
set -eu
umask 077
cd "$(dirname "$0")/../.."
VITRUVIO_PYTHON=${VITRUVIO_PYTHON:?set VITRUVIO_PYTHON to an absolute interpreter path}
case "$VITRUVIO_PYTHON" in /*) ;; *) exit 2 ;; esac
scratch=$(mktemp -d)
project="empireo-phase-$(openssl rand -hex 8)"
script="$PWD/infra/scripts/phase_one.py"
compose() {
    docker compose -p "$project" -f "$scratch/infra/compose.yaml" -f "$scratch/infra/compose.app.yaml" \
      -f "$scratch/infra/compose.released.yaml" -f "$scratch/infra/isolated.yaml" "$@"
}
started=0
clean() {
    status=$?
    if [ "$started" = 1 ] && [ "$status" != 0 ]; then compose ps -a || true; fi
    if [ "$started" = 1 ]; then compose down --volumes --remove-orphans --rmi local || echo "Compose cleanup failed: $project" >&2; fi
    rm -rf "$scratch"
}
trap clean EXIT
trap 'exit 1' INT TERM HUP
# Resolve the local engine before hiding Docker Desktop's context metadata.
# The test publishes on loopback and cannot safely target a remote daemon.
if [ -n "${DOCKER_CONTEXT:-}" ] || [ -z "${DOCKER_HOST:-}" ]; then
    DOCKER_HOST=$(docker context inspect --format '{{.Endpoints.docker.Host}}')
fi
case "$DOCKER_HOST" in
    unix:///*) ;;
    *) echo "Phase one requires a local Docker socket" >&2; exit 2 ;;
esac
export DOCKER_HOST
unset DOCKER_CONTEXT
plugin="${DOCKER_CONFIG:-$HOME/.docker}/cli-plugins/docker-compose"
export HOME="$scratch/home" XDG_STATE_HOME="$scratch/state" XDG_CONFIG_HOME="$scratch/config"
export XDG_CACHE_HOME="$scratch/cache" DOCKER_CONFIG="$scratch/docker"
mkdir -p "$HOME" "$XDG_STATE_HOME" "$XDG_CONFIG_HOME" "$XDG_CACHE_HOME" "$DOCKER_CONFIG"
if [ -x "$plugin" ]; then
    mkdir -p "$DOCKER_CONFIG/cli-plugins"
    ln -s "$plugin" "$DOCKER_CONFIG/cli-plugins/docker-compose"
fi
unset VITRUVIO_REGISTRY_TOKEN VITRUVIO_REGISTRY_USERNAME VITRUVIO_CONFIG VITRUVIO_BRAIN VITRUVIO_PROJECT
unset DOCKER_TOKEN DOCKER_USERNAME DOCKER_PASSWORD VITRUVIO_RESUME_REGISTRY
export PHASE_RELEASED_CLIENT=1 PHASE_INTERRUPT_UPLOAD=0
if [ "${1:-}" = --candidate ]; then
    export PHASE_RELEASED_CLIENT=0
    shift
fi
if [ "${1:-}" = --released-client ]; then export PHASE_RELEASED_CLIENT=1; shift; fi
if [ "${1:-}" = --interrupt-upload ]; then
    [ "$PHASE_RELEASED_CLIENT" = 0 ] || { echo "Interrupted upload requires --candidate" >&2; exit 2; }
    export PHASE_INTERRUPT_UPLOAD=1 VITRUVIO_RESUME_REGISTRY=127.0.0.1:15552
    shift
fi
[ "$#" = 0 ] || exit 2
if [ "$PHASE_RELEASED_CLIENT" = 1 ] && [ "${PHASE_CONFIG_ONLY:-0}" != 1 ]; then
    "$VITRUVIO_PYTHON" -I infra/scripts/verify_phase_client.py "${VITRUVIO_BUNDLE:?provide release archive}" "${VITRUVIO_SDK_WHEEL:?provide client SDK wheel}"
fi
git archive HEAD -o "$scratch/source.tar"
tar -xf "$scratch/source.tar" -C "$scratch"
cd "$scratch"
test -f infra/compose.released.yaml
test -f infra/registry/proxy.conf.template
"$VITRUVIO_PYTHON" -I infra/scripts/gen-dev-keys.py
"$VITRUVIO_PYTHON" - <<'PY'
from pathlib import Path

path = Path("infra/registry/config.yml")
config = path.read_text().replace("host.docker.internal:8000/hooks", "127.0.0.1:8000/hooks")
if "url: http://127.0.0.1:8000/hooks/registry" not in config:
    raise SystemExit("expected the isolated webhook")
path.write_text(config)
PY
cat > infra/isolated.yaml <<'EOF'
services:
  postgres:
    ports: !reset []
  redis:
    ports: !reset []
  registry:
    ports: !override ["127.0.0.1:15552:5050","127.0.0.1:18002:8000"]
    environment:
      REGISTRY_AUTH_TOKEN_REALM: http://127.0.0.1:18002/v2/token
  web:
    # Offline fixtures for anonymous rendering only. No Clerk session is issued.
    environment:
      NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY: pk_test_Y2xlcmsuZXhhbXBsZS5pbnZhbGlkJA
      CLERK_SECRET_KEY: sk_test_offline_fixture_only
      CLERK_TELEMETRY_DISABLED: "1"
      NEXT_TELEMETRY_DISABLED: "1"
    ports: !override ["127.0.0.1:13002:3000"]
EOF
compose config -q
if [ "${PHASE_CONFIG_ONLY:-0}" = 1 ]; then exit 0; fi
started=1
if [ "${PHASE_SKIP_WEB:-0}" = 1 ]; then
    compose up -d --build --wait --wait-timeout 120 api jobs registry-proxy
else
    compose up -d --build --wait --wait-timeout 120
    curl --fail --retry 5 --retry-connrefused --max-time 60 --silent --show-error -o /dev/null http://localhost:13002/en
fi
for service in api jobs; do
    compose exec -T "$service" python -c 'from importlib.metadata import version
from importlib.util import find_spec
print("Platform SDK", version("pyboltzmann"))
if find_spec("vitruvio") is not None:
    raise SystemExit("Unexpected runtime in platform image")'
done
# Start the disposable signer only after the Docker build. Never use the user's agent.
ssh-keygen -q -t ed25519 -N '' -C phase-test -f "$scratch/signer"
ssh-agent sh -ec '
    ssh-add -q "$1"
    if [ "$PHASE_RELEASED_CLIENT" = 1 ]; then
        exec "$2" -I "$3" "$4" "$1.pub"
    fi
    exec "$2" "$3" "$4" "$1.pub"
' sh "$scratch/signer" "$VITRUVIO_PYTHON" "$script" "$project"
