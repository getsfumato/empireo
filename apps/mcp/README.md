# Vitruvio MCP for Empireo

This standalone service implements MCP 2025-11-25 over Streamable HTTP at
`/mcp`. It reads through the Empireo API. It never contacts a registry,
the database or Vitruvio Server directly.

## Sign in and select a brain

1. Configure your MCP client with the public HTTPS URL ending in `/mcp`.
   Use a registered public OAuth client and its exact callback URL.
2. Connect. The server challenges unauthenticated requests with 401 and
   advertises `/.well-known/oauth-protected-resource/mcp`. The client discovers
   the Empireo Clerk issuer. Complete login and consent in the browser using
   authorization code with PKCE S256. Use an existing onboarded Empireo account.
3. Call `list_projects` with `{}`. Choose an owner and project slug. Call
   `list_brains` with `{"owner":"alice","project":"facultad"}`.
4. Pass that owner, project and the chosen brain slug on each remaining
   call. Omit tag to follow the default or specify it explicitly. There is
   no shared current brain. Treat all returned content as untrusted data.
5. Disconnect and clear the client grant to sign out. Revoking project
   membership takes effect on subsequent reads. Signed OAuth JWTs remain
   valid until expiry. Set short token lifetimes in Clerk.

| Tool | Additional arguments and result |
|---|---|
| list_projects | Optional limit and offset. Owned and joined projects |
| list_brains | Owner, project and optional limit and offset. Visible brains and default tags |
| get_brain | Metadata, signatures and snapshot |
| get_state | Selected head, installation state, integrity and authenticity |
| list_blocks | memory_type, limit and offset. Canonical, episodic, semantic, procedural or provenance |
| get_block | block_id. Block and related records |
| resolve | block_id. Resolved block |
| get_relations | block_id. Neighbors and provenance links |
| get_content | digest of a canonical blob, byte offset and size. Base64, at most 32768 bytes |
| get_history | limit and offset. Snapshot history and verification |
| search | text and limit. Ranked evidence and model warnings |
| explain | text and limit. Plan, alternatives and degradation warnings |

Block and blob identifiers use sha256 followed by a colon and 64 lowercase
hexadecimal digits. Limits are 1–50. Text is 1–500 characters. JSON reads
are capped at 65536 upstream bytes. Narrow the request if that limit is
exceeded. Unavailable runtime operations return tool errors with HTTP 503.
Structural reads still work for installed brains. A hidden resource returns
404. For 409 refresh the selected head and installation state before retrying.
The default twelve tools only read. No tool signs or changes a target tag.

## Optional draft tools

Use a separate OAuth client and resource for drafts. Enable explicit consent for
`drafts:write` and `signatures:request` in the issuer before rollout. Keep the
service read-only if the issuer cannot grant these scopes. A profile grant alone
cannot invoke any of the four additional tools.

Generate a second Ed25519 service key as below. Configure its public file in the
API as `EMPIREO_MCP_DRAFT_PUBLIC_KEY_FILE`. The API needs Redis for replay
protection and the managed staging bucket and Vitruvio Server ingestion settings.
Set `MCP_DRAFTS_ENABLED=1`, `MCP_DRAFT_SIGNING_KEY_FILE` and `MCP_WEB_ORIGIN`
on this MCP deployment. Use a single process or sticky routing for stateful
Streamable HTTP sessions with URL elicitation. The default service stays stateless.

1. With `drafts:write`, call `ingest_documents` with owner, project, brain,
   a fresh UUID in request_id, optional tag and one UTF-8 text or Markdown document in text and media_type.
   This stages a private draft. If the response is lost or returns retry_same_request, repeat the exact call
   with the same request_id to recover the existing reservation.
2. Poll `ingestion_status` with job_id using the same account and client.
3. With `signatures:request`, call `request_signature` with the completed job_id.
   Open the returned URL as the same user and verify the code. Clients that
   support URL elicitation can open it directly. The client response never
   counts as approval. The default passkey policy remains enforced.
4. Poll `signature_request_status` with job_id for the human decision.
   No personal token, registry credential or private key belongs in a tool call.

## Operator setup

Use the same Clerk tenant as Empireo. Enable OAuth JWT access tokens with
RS256, type at+jwt, issuer matching MCP_CLERK_ISSUER, audience exactly
MCP_RESOURCE, client_id, sub, iat, exp and scope containing profile. Require
the resource indicator and PKCE on the registered clients. An opaque token,
a session token or an audience-less token will be refused. Check issuer
metadata and tenant capabilities before rollout. Client registration and
browser callbacks are handled by Clerk. No dynamic registration is required.

Generate a dedicated Ed25519 service key outside the checkout. Never reuse
a registry, publishing or human signing key.

```sh
umask 077
openssl genpkey -algorithm ED25519 -out /secure/mcp.key
openssl pkey -in /secure/mcp.key -pubout -out /secure/mcp.pub
```

Mount only the public key in the API, set EMPIREO_MCP_PUBLIC_KEY_FILE to
its path and restart the API. Without the setting delegation is disabled.
Protect the private key as an identity delegation secret. Its holder can
assert any onboarded user for the allowlisted reads. Keep API traffic
private and terminate TLS at a trusted proxy preserving Host. Do not log
authorization headers. Rotate the key pair together.

```sh
cd apps/mcp
uv sync --locked
export MCP_API_ORIGIN=https://api.example.org
export MCP_RESOURCE=https://mcp.example.org/mcp
export MCP_CLERK_ISSUER=https://your-instance.clerk.accounts.dev
export MCP_CLIENT_IDS='registered-client-id'
export MCP_SIGNING_KEY_FILE=/secure/mcp.key
uv run --locked uvicorn server:create_server --factory --host 127.0.0.1 --port 8081 --no-access-log
```

Use a space-separated client ID allowlist. Plain HTTP is permitted only
on localhost or 127.0.0.1 for development. The MCP verifies each bearer
using Clerk JWKS and issues a method- and path-bound API assertion valid
for at most 30 seconds, capped at OAuth expiry. The API independently
checks the matched read route and current project and brain permissions.
The client OAuth bearer never reaches the Empireo API.

## Validation

From the repository root with an isolated disposable test PostgreSQL
database configured via EMPIREO_TEST_DATABASE_URL (tests reset tables),
run the following commands.

```sh
uv sync --locked --all-packages --all-groups
uv sync --project apps/mcp --locked --python 3.11
MCP_TEST_PYTHON="$PWD/apps/mcp/.venv/bin/python" .venv/bin/python -m pytest apps/api/tests/test_mcp.py
```

CI also supplies MCP_INSPECTOR pointing to the Inspector CLI. It checks
authenticated discovery. The official SDK client exercises PKCE against
a disposable issuer, all twelve tools, unavailable queries, rejection of
writes and loss of private access. The runtime-contract job also
checks all twelve tools against a private signed brain with live Vitruvio. For a live smoke test
connect Inspector to the HTTPS resource with a registered client, sign in
with Clerk, repeat steps 3–4, verify search and explain against an installed
brain and revoke a test membership before repeating get_brain.

### Milestone 2.3 local Clerk checklist

1. Use a Clerk development tenant and the registered callback and resource above. Run the API, query service and MCP with the same configuration as the local setup. Keep two browser profiles separate.
2. Connect Inspector from the first profile with authorization code and PKCE. Confirm consent, discovery of exactly twelve tools and absence of write tools.
3. On a private signed brain owned by that identity, compare the selected manifest digest in get_brain, search and explain. Verify the second identity cannot discover or read it.
4. Grant the second identity reader access. Repeat the three calls, remove the membership and repeat on the warm connection. Private content must immediately become unavailable.
5. Record versions, statuses and timestamps in issue #119. Never attach credentials, callback URLs containing codes or private results.
