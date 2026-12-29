# 12. Strict registry expiry

Proposed. Supersedes the no-callback rule in ADR-0003 and the static hosted bearer
in ADR-0004. Distribution listens only on loopback in the proxy network namespace.
The proxy authorizes every new request through the API and fails closed on outage.
Distribution enforces scope and generates challenges. In-flight requests may finish.
Revoking a device prevents new issuance. Existing grants expire within 60 seconds.
The tokens of a draft job are the exception (ADR-0019).
Hosted reads obtain fresh repository-scoped credentials per request through access_for.

Deploy clients with bearer refresh before switching the registry. Reduce any
EMPIREO_TOKEN_TTL_SECONDS above 60 before restarting the API. Larger values now
fail configuration validation. The local frontend binds loopback by default.
Verify long uploads and Range reads before rollout. Roll back the stack together
if token exchange fails, keeping the backend port unpublished.
