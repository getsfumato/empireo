# Private query gateway

The minimum tested server is Vitruvio v0.37.4. Configure the HTTPS search
endpoint and service token together. Every search sends the authorized
manifest digest and a short-lived repository pull token. An incompatible
server fails closed. Never retry without the digest.

The API exposes only a code under `detail` and, for recognized runtime
errors below, a boolean `retryable`. It discards upstream messages and hints.

| HTTP | Public codes |
| --- | --- |
| 400 | CONFIG_INVALID, USAGE, QUERY_FAILED, MEMORY_TYPE_INVALID, ACTOR_ID_INVALID, CATALOG_INVALID, BRANCH_NAME_INVALID |
| 403 | DESTINATION_REFUSED, POLICY_REFUSED |
| 404 | not_found (NOT_FOUND, REFERENCE_NOT_FOUND, BLOCK_NOT_FOUND, BRANCH_NOT_FOUND, BRAIN_NOT_FOUND, code only) |
| 409 | MANIFEST_CHANGED (code only, refresh authorization and head before retrying) |
| 409 | BUSY, SESSION_BUSY, BRAIN_STALE, OCI_TAG_MOVED, PUSH_RACED, DIVERGED, COMMIT_FAILED, RECONCILE_OPEN, RECONCILE_BLOCKED, RECONCILE_FAILED, RESOLUTION_REFUSED, ROLLBACK_REFUSED, BRANCH_EXISTS, BRANCH_UNMERGED, BRANCH_REFUSED |
| 410 | BLOCK_TOMBSTONED |
| 422 | USAGE, VALIDATION_REJECTED, AUTHENTICITY_FAILED, NO_COMMON_ANCESTOR |
| 502 | REGISTRY_FAILED |
| 503 | INSTALL_INTERRUPTED, RUNTIME_UNAVAILABLE (other well-formed 503 errors) |

Invalid search digests and missing or non-list `evidence.matches` return 502 RUNTIME_ERROR. An empty list is valid.

Other status/code pairs, malformed errors, redirects and transport failures
return 502 RUNTIME_ERROR. Timeouts return 504 RUNTIME_TIMEOUT. Missing
configuration returns 503 RUNTIME_UNAVAILABLE. These responses carry only a code.

The runtime-contract CI job builds the release commit separately from Empireo.
Only the disposable Distribution registry uses plain HTTP and anonymous pulls.
The server requires gateway authentication and delegation. Registry enforcement
and end-user authorization are tracked in #118. Draft dispatch stays disabled.
