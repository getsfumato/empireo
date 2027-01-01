#!/bin/bash
# The addresses of an environment's API and registry. The web's are made by vercel.sh, and Clerk's by infra/clerk/setup.sh.
#
#   infra/deploy/dns.sh <production|staging> <ip> [--apply]
# shellcheck source=infra/deploy/lib.sh
. "$(dirname "$0")/lib.sh"
environment=$1 ip=$2
[[ $ip =~ ^[0-9]{1,3}(\.[0-9]{1,3}){3}$ ]] || { say "not an address: $ip"; exit 1; }
need vercel "npm install --global vercel"
host_of "$environment" >/dev/null
suffix=""
[ "$environment" = production ] || suffix=.staging
have=$(vercel dns ls "$domain" 2>&1)
for name in "api$suffix" "registry$suffix"; do
  if grep -Eq "^ *rec_[^ ]+ +$name +A +" <<<"$have"; then
    say "$name.$domain is there: $(grep -E " $name +A +" <<<"$have" | awk '{print $4}')"
  else
    run vercel dns add "$domain" "$name" A "$ip"
  fi
done
