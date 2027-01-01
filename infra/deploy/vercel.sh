#!/bin/bash
# The web's project: its environments, their variables and their domains. Needs the team on the Pro plan, `vercel login`
# and the repository connected (Settings > Git), which is what makes a preview of each pull request.
#
#   infra/deploy/vercel.sh [--apply]                       the project, what is public, and the domains
#   infra/deploy/vercel.sh clerk <production|staging>      Clerk's two keys, from the input: one NAME=value per line
#
# Staging is a custom environment (Pro). It has no Vercel login in front: `vitruvio` could not reach it.
# shellcheck source=infra/deploy/lib.sh
. "$(dirname "$0")/lib.sh"
need vercel "npm install --global vercel"
need jq "brew install jq"
project=empireo
api() { vercel api "$@"; }

if [ "${1:-}" = clerk ]; then
  environment=$2
  host_of "$environment" >/dev/null
  while IFS='=' read -r name value; do
    case $name in
      NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY) kind=--no-sensitive ;;
      CLERK_SECRET_KEY) kind=--sensitive ;;
      "") continue ;;
      *) say "not one of Clerk's: $name"; exit 1 ;;
    esac
    [ -n "$value" ] || { say "$name is empty"; exit 1; }
    printf %s "$value" | vercel env add "$name" --environment "$environment" --project "$project" "$kind" --force --confirm-name "$name" --yes >/dev/null
    say "$name is set in $environment"
  done
  exit 0
fi

if ! api "/v9/projects/$project" >/dev/null 2>&1; then
  run vercel api /v11/projects -X POST -f name=$project -f framework=nextjs -f rootDirectory=apps/web
fi
if ! api "/v9/projects/$project/custom-environments" 2>/dev/null | jq -e '.environments[]? | select(.slug == "staging")' >/dev/null; then
  run vercel api "/v9/projects/$project/custom-environments" -X POST -f slug=staging
fi
for environment in production staging preview; do
  # a preview of a pull request reads staging
  case $environment in production) site=$domain suffix="" ;; *) site=staging.$domain suffix=.staging ;; esac
  for pair in "NEXT_PUBLIC_EMPIREO_SITE_URL=https://$site" "NEXT_PUBLIC_EMPIREO_REGISTRY_HOST=registry$suffix.$domain" \
    "EMPIREO_API_ORIGIN=https://api$suffix.$domain"; do
    run vercel env add "${pair%%=*}" --environment "$environment" --project "$project" --value "${pair#*=}" --no-sensitive --force --confirm-name "${pair%%=*}" --yes
  done
done
run vercel domains add "$domain" "$project"
run vercel domains add "www.$domain" "$project" --redirect "$domain" --redirect-status-code 308
staging=$(api "/v9/projects/$project/custom-environments" 2>/dev/null | jq -r '.environments[]? | select(.slug == "staging") | .id' || true)
run vercel api "/v10/projects/$project/domains" -X POST -f "name=staging.$domain" -f "customEnvironmentId=${staging:-<staging above>}"
