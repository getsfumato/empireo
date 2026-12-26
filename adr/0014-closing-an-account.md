# ADR-0014: Closing an account deletes the person and retires the handle

**Decision status:** Proposed, 2026-12-26. Builds on ADR-0002.

## Context

A person must be able to leave. Clerk's window could delete the identity, but the API kept what it owned: the foreign
key from `usage_events` made the webhook fail for anyone with measured usage (#97). The handle is also more than a
name. It is the first part of every repository and the subject of trust-root keys, both of which outlive the account.

## Decision

- **Empireo's own page closes the account**, with `DELETE /me`. It takes the typed handle and a sign-in no older than
  ten minutes, read from `fva` in Clerk's session token. Clerk's window no longer offers it.
- **The identity goes first, then the rows:** projects, brains, keys, tokens and credentials. If the second half fails,
  Clerk's `user.deleted` webhook finishes it. Both use the same function.
- **The handle goes to `retired_handles`** and nobody else gets it.
- **Measured usage stays, without an owner** (`usage_events.user_id` becomes null).
- **Stored layers are not deleted.** No token is granted for a repository that no brain names, and layers may be
  shared with other brains.

## Consequences

- A session token that outlives the account by a few seconds does not create it again: a user Clerk does not know is a
  401 when a Clerk key is configured.
- Without a Clerk secret key the API cannot close accounts and says so.
- Storage of closed accounts is still paid for until the registry collects garbage.

## What was rejected

- **Handing the projects to another member.** Ownership is the namespace of the repository; moving it needs a rename,
  which Empireo does not have.
- **Freeing the handle after some time.** A trust root elsewhere never expires.
