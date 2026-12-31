# Data model

Entity–relationship diagram of empireo's own database (Postgres). Everything the protocol defines (blocks,
compositions, snapshots, trust roots, signatures) lives in the OCI registry and in installed brains; the tables
here are the forge's index over it plus the people, projects and permissions the protocol deliberately leaves to
"the forge". Identity, sessions, OAuth and passkeys live in Clerk: `USER.clerk_user_id` is the only link.

```mermaid
erDiagram
    USER ||--o{ SSH_KEY : registers
    USER ||--o{ PERSONAL_ACCESS_TOKEN : issues
    USER ||--o{ REGISTRY_CREDENTIAL : stores
    USER ||--o{ PROJECT : owns
    USER ||--o{ PROJECT_MEMBER : "is member"
    PROJECT ||--o{ PROJECT_MEMBER : has
    PROJECT ||--o{ BRAIN : contains
    REGISTRY_CREDENTIAL |o--o{ BRAIN : "reads external"
    BRAIN ||--o{ BRAIN_HEAD : "tag → digest"
    BRAIN_HEAD }o--o| BRAIN_INSTALL : "cached by manifest digest"
    BRAIN ||--o{ SNAPSHOT : "indexed history"
    SNAPSHOT ||--o{ SIGNATURE : "signed by"
    SNAPSHOT ||--o{ TRUST_ROOT_KEY : authorizes
    SSH_KEY |o--o{ SIGNATURE : "matches fingerprint"
    SSH_KEY |o--o{ TRUST_ROOT_KEY : "matches fingerprint"
    BRAIN ||--o{ PROPOSAL : receives
    USER |o--o{ PROPOSAL : opens
    BRAIN |o--o{ REGISTRY_EVENT : "push events"

    USER {
        uuid id PK
        text clerk_user_id UK
        text handle UK "lowercase, valid OCI path component"
        text email
        text display_name
        text avatar_url
        text github_login "from Clerk's GitHub connection"
        timestamptz created_at
    }
    SSH_KEY {
        uuid id PK
        uuid user_id FK
        text fingerprint "SHA256:..., unique per user and among verified keys"
        text public_key "<type> <base64>"
        text key_type
        text title
        text source "manual|github"
        timestamptz verified_at "null until the key signed for the account"
    }
    PERSONAL_ACCESS_TOKEN {
        uuid id PK
        uuid user_id FK
        text name
        text token_hash
        text prefix
        text[] scopes "registry:read|registry:write"
        timestamptz expires_at
        timestamptz last_used_at
        timestamptz revoked_at
    }
    REGISTRY_CREDENTIAL {
        uuid id PK
        uuid user_id FK
        text host
        text username
        bytea token_ciphertext
        text provider "oci|…"
        jsonb config "non-secret provider metadata"
        text status "unverified|active|auth_failed|unreachable"
        bool can_pull
        bool can_push
        timestamptz last_checked_at
        text last_error_code
    }
    PROJECT {
        uuid id PK
        uuid owner_user_id FK
        text slug "unique per owner"
        text name
        text description
        timestamptz created_at
    }
    PROJECT_MEMBER {
        uuid project_id PK,FK
        uuid user_id PK,FK
        text role "owner|maintainer|reader"
    }
    BRAIN {
        uuid id PK
        uuid project_id FK
        text slug "unique per project"
        text description
        text visibility "public|private"
        text provider "hosted|external"
        text repository UK "<host>/<handle>/<project>-<brain>"
        text default_tag "latest"
        uuid external_credential_id FK "nullable"
        bool external_can_push
        timestamptz last_synced_at
        text sync_error_code
        bytea webhook_secret_ciphertext "nullable"
        text sync_etag "nullable HEAD validator"
        timestamptz next_poll_at
        int poll_failures
        bool sync_pending
        timestamptz sync_requested_at
        timestamptz created_at
    }
    BRAIN_HEAD {
        uuid brain_id PK,FK
        text tag PK
        text manifest_digest
        text snapshot_digest
        text branch "main|<name>|null"
        int protocol_version
        jsonb schema_versions
        text trust_root_digest
        jsonb module_summary
        text[] signature_refs
        int history_count "snapshots in the history layer"
        text authenticity "the index's reading of the head"
        jsonb signers
        timestamptz resolved_at
        uuid pushed_by_user_id FK "nullable"
    }
    BRAIN_INSTALL {
        text manifest_digest PK
        text repository
        text tag
        text path
        text state "planned|installing|ready|failed|evicted"
        text snapshot_digest
        bigint fetch_bytes
        bigint disk_bytes
        int block_count
        bool integrity "verify()"
        jsonb roots
        timestamptz verified_at
        jsonb authenticity "auth_status()"
        jsonb attribution
        text[] signature_refs
        timestamptz last_used_at
        jsonb error
    }
    SNAPSHOT {
        uuid brain_id PK,FK
        text digest PK
        text[] parents
        timestamptz created_at "declared by the writer, never normative"
        jsonb labels
        text trust_root_digest
        int block_count
        jsonb modules
        jsonb actors
        text authenticity "authorized|unsigned|attributable|unauthorized|unknown"
        bool authorized
        bool integrity
        text source "history_layer|runtime"
        timestamptz indexed_at
    }
    SIGNATURE {
        uuid brain_id PK,FK
        text referrer_digest PK
        text snapshot_digest FK
        text key_fingerprint
        text[] scopes
        text record_digest
        text outcome "nullable"
        uuid user_id FK "nullable"
        timestamptz seen_at
    }
    TRUST_ROOT_KEY {
        uuid brain_id PK,FK
        text snapshot_digest PK,FK
        text fingerprint PK
        text public_key
        text subject
        text[] scopes
        int since
        int retired_from "nullable"
        text compromised_from "nullable"
        bool active
        uuid user_id FK "nullable"
    }
    PROPOSAL {
        uuid id PK
        int number "per target brain"
        uuid target_brain_id FK
        text target_branch
        text source_repository
        text source_tag
        text source_snapshot_digest
        text title
        text body
        text target_head_digest_at_plan
        text state "open|planning|planned|blocked|merged|closed|failed"
        text ancestor_digest
        jsonb plan_summary
        jsonb plan
        jsonb authenticity "stance OFFERED"
        uuid opened_by FK
        uuid planning_user_id FK "nullable, the account that asked for the current plan"
        uuid plan_attempt "nullable, claimed when planning starts"
        timestamptz created_at
        timestamptz planned_at
        text merged_snapshot_digest
    }
    REGISTRY_EVENT {
        text id PK "the registry's event id"
        timestamptz received_at
        text action
        text repository
        text tag
        text digest
        text media_type
        text actor
        jsonb raw
        timestamptz processed_at
        timestamptz queued_at "dispatch claim; stale claims can be recovered"
        int attempts
        timestamptz next_attempt_at
        jsonb error
    }
```

## Rules the diagram cannot say

- `USER.handle` and `PROJECT.slug`/`BRAIN.slug` must match the OCI path-component grammar
  `^[a-z0-9]+(?:(?:[._]|__|-+)[a-z0-9]+)*$`, because they become a repository name: `<handle>/<project>-<brain>`
  (the same derivation vitruvio's ADR-0010 uses). Two pairs can spell the same name (`a-b` + `c`, `a` + `b-c`), so
  `repository_names` keeps every name given out, also after its brain is gone (`gone_at`, and `emptied_at` once the
  registry lost its tags), and none is given out twice.
- `BRAIN_INSTALL` is keyed by manifest digest alone: the same artifact installed for two brains (a fork) is one
  cache entry. Eviction is LRU by bytes and age and never touches an entry in use or a hosted brain's current head.
- `SIGNATURE.user_id` and `TRUST_ROOT_KEY.user_id` are derived joins on a verified `SSH_KEY.fingerprint`, materialised so the
  UI can show "@handle" without a lookup per row; a key nobody proved renders as *claimed*.
- `SNAPSHOT.authenticity` is the protocol's four-state verdict and is stored separately from `integrity`: the two
  verdicts never collapse into one column, one badge, or one boolean.
- `PROPOSAL` is the only object the protocol does not define. Its source is a snapshot in another repository (or a
  `br.*` tag of the target) whose parent lies in the target's history; everything else about it is computed by
  `reconcile plan` and cached in `plan`.

### Proposal source binding

planning_user_id references the initiating user and becomes null on deletion.
source_brain_id is an immutable identity retained after deletion. external_at_open
permits anonymous access only. Historical rows with neither binding stay hidden
until the original source identity can be verified independently.
