#!/bin/bash
# What the workflows need to deploy an environment. The private key and the Vercel token are read from files, so that they
# are never an argument. Needs `gh auth login`.
#
#   infra/deploy/github.sh <production|staging> <ip> <file of the private key> <file of the Vercel token> [--apply]
#
# Nothing is deployed until the variable EMPIREO_DEPLOY of the repository names the environment (docs/deploy.md).
# shellcheck source=infra/deploy/lib.sh
. "$(dirname "$0")/lib.sh"
environment=$1 ip=$2 key=$3 token=$4
host_of "$environment" >/dev/null
need gh "brew install gh"
repo=getsfumato/empireo
case $environment in production) branch=main ;; staging) branch=development ;; esac
[ -s "$key" ] && [ -s "$token" ] || { say "both files have to be there"; exit 1; }
known=$(ssh-keyscan -t ed25519 "$ip" 2>/dev/null)
[ -n "$known" ] || { say "$ip does not answer to SSH"; [ -z "$apply" ] || exit 1; }
say "compare with the machine's own, in the web console: ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub"
[ -z "$known" ] || ssh-keygen -lf - <<<"$known" >&2
secret() {
  if [ -n "$apply" ]; then gh secret set "$2" --repo "$repo" --env "$1" <"$3"; else say "  would set the secret $2 of $1"; fi
}
for part in backend web watch; do
  # only the branch of the environment gets its secrets; the daily look runs from main
  allowed=$branch
  [ "$part" != watch ] || allowed=main
  if [ -n "$apply" ]; then
    gh api -X PUT "repos/$repo/environments/$environment-$part" --input - >/dev/null \
      <<<'{"deployment_branch_policy": {"protected_branches": false, "custom_branch_policies": true}}'
    grep -qx "$allowed" <<<"$(gh api "repos/$repo/environments/$environment-$part/deployment-branch-policies" --jq '.branch_policies[].name')" ||
      gh api -X POST "repos/$repo/environments/$environment-$part/deployment-branch-policies" -f name="$allowed" >/dev/null
  else
    say "  would make the environment $environment-$part, for $allowed"
  fi
done
for part in backend watch; do
  secret "$environment-$part" EMPIREO_DEPLOY_KEY "$key"
  run gh variable set EMPIREO_DEPLOY_HOST --repo "$repo" --env "$environment-$part" --body "$ip"
  run gh variable set EMPIREO_KNOWN_HOSTS --repo "$repo" --env "$environment-$part" --body "$known"
done
secret "$environment-web" VERCEL_TOKEN "$token"
say "VERCEL_ORG_ID and VERCEL_PROJECT_ID are variables of the repository: vercel link, and then .vercel/project.json"
