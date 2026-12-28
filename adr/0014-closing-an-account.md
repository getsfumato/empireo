# ADR-0014: Closing an account deletes the person and retires the handle

**Decision status:** Proposed, 2026-12-26. Builds on ADR-0002.

## Context

A person must be able to leave. Clerk's window could delete the identity, but the API kept what it owned: the foreign
key from `usage_events` made the webhook fail for anyone with measured usage (#97). The handle is also more than a
name. It is the first part of every repository and the subject of trust-root keys, both of which outlive the account.

## Decision

- **Empireo's own page closes the account**, with `DELETE /me`. It takes the typed handle and a sign-in no older than
  ten minutes, read from `fva` in Clerk's session token. Clerk's window no longer offers it.
  Someone who signed in with a second factor confirms both.
- **The identity goes first, then the rows:** projects, brains, keys, tokens and credentials. `users.closing_at` is
  saved before Clerk is asked. When the answer is lost, or the API stops halfway, a job asks Clerk every five minutes
  what became of the identity: gone, the rows go too; still there, the account goes on as before. The `user.deleted`
  webhook does the same sooner, where it is set up.
- **`closed_accounts` remembers the Clerk id and the handle.** Nobody else gets the handle, and neither a leftover
  session nor a webhook delivered late brings the account back.
- **Measured usage stays, without an owner** (`usage_events.user_id` becomes null).
- **Stored layers go later**, with the worker and the registry's next collection (ADR-0017). No token is granted for a
  repository that no brain names.

## Consequences

- Until a closing that was cut short is settled, the account's access tokens still work: a few minutes, given a worker.
- Unpacked brains in the API's cache stay a few minutes, until the worker deletes them. No route reaches them without the
  brain.
- Without a Clerk secret key the API cannot close accounts and says so.
- Storage of closed accounts is still paid for until the registry collects garbage.

## What was rejected

- **Handing the projects to another member.** Ownership is the namespace of the repository; moving it needs a rename,
  which Empireo does not have.
- **Freeing the handle after some time.** A trust root elsewhere never expires.
