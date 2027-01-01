#!/bin/bash
# Clerk's production instance. Running it again changes only what differs. Staging uses the development instance.
#
#   infra/clerk/setup.sh create [--apply]    make the instance: then add the DNS records it prints, with `vercel dns add`
#   infra/clerk/setup.sh config [--apply]    config.json, and the OAuth application of `vitruvio empireo login`
#   infra/clerk/setup.sh check               say what differs from config.json; fails if something does
#
# By hand, because Clerk has no API for it: the credentials of Google and GitHub, and the webhook
# (https://api.empireo.studio/hooks/clerk, events user.created, user.updated and user.deleted).
# Sign-up starts restricted. Opening is one line of config.json: sign_up_mode, "public".
# shellcheck source=infra/deploy/lib.sh
. "$(dirname "$0")/../deploy/lib.sh"
need clerk "brew install clerk/stable/clerk"
need jq "brew install jq"
app=app_3L3upcGQeCmg6od3GM90Lu6Jaxg
here=$(cd "$(dirname "$0")" && pwd)
prod() { clerk api "$@" --app "$app" --instance prod </dev/null; }
# without the instance the other commands wait for an answer that does not come
exists() {
  clerk api "/platform/applications/$app" --platform </dev/null 2>/dev/null |
    jq -e '.instances[]? | select(.environment_type == "production")' >/dev/null
}

differs() {
  # only what config.json names
  clerk config pull --app "$app" --instance prod 2>/dev/null |
    jq -r --slurpfile want "$here/config.json" '. as $have | $want[0] | paths(type != "object" and type != "number" or type == "number") as $p
      | select(($p | map(type) | index("number")) == null) | getpath($p) as $w | select(($w | type) != "object")
      | select(($have | getpath($p)) != $w) | "\($p | join(".")): \($have | getpath($p)) instead of \($w)"'
}

case "${1:-}" in
  create)
    run clerk deploy --domain "$domain"
    say "then: clerk deploy status, add its DNS records, and clerk deploy status --wait"
    ;;
  config)
    exists || { say "there is no production instance yet: setup.sh create"; exit 1; }
    if [ -n "$apply" ]; then
      clerk config patch --app "$app" --instance prod --file "$here/config.json" --yes
    else
      clerk config patch --app "$app" --instance prod --file "$here/config.json" --dry-run || say "  (there is no production instance yet)"
    fi
    # an access token that says who it is for, which the API requires (EMPIREO_PUBLIC_API_URL)
    run clerk api /instance/oauth_application_settings --app "$app" --instance prod -X PATCH --yes \
      -d '{"oauth_jwt_access_tokens": true, "aud_claim_enabled": true, "pkce_required": true}'
    have=$(prod /oauth_applications 2>/dev/null | jq -r '(.data? // .)[]? | select(.name == "Vitruvio CLI") | .client_id' || true)
    if [ -z "$have" ]; then
      want='{"name": "Vitruvio CLI", "public": true, "device_authorization_grant_enabled": true, "consent_screen_enabled": true, "scopes": "openid profile offline_access"}'
      if [ -n "$apply" ]; then
        have=$(prod /oauth_applications -X POST --yes -d "$want" | jq -r .client_id)
      else
        say "  would make the public OAuth application Vitruvio CLI, with the device grant"
      fi
    fi
    # it is public: it goes in every login
    [ -z "$have" ] || echo "EMPIREO_CLI_CLIENT_ID=$have"
    ;;
  check)
    exists || { say "there is no production instance yet: setup.sh create"; exit 1; }
    found=$(differs)
    [ -z "$found" ] || { echo "$found"; exit 1; }
    echo "as config.json says"
    ;;
  *) say "create, config or check"; exit 1 ;;
esac
