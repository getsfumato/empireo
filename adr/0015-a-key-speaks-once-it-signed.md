# ADR-0015: A key speaks for an account once it signed for it

**Decision status:** Proposed, 2026-12-27. Builds on ADR-0002.

## Context

Empireo shows "signed by @handle" when a signature's fingerprint matches an SSH key on that account. A public key is
public, and any account could list any key, even all those of another GitHub user. The first to list it was named as
the author of everything it signed, and its real owner could not list it any more (#94).

## Decision

- **A listed key names nobody.** Any account may list any key. Only a verified one turns a fingerprint into a handle.
- **A key is verified by signing** our message with `ssh-keygen -Y sign`. The message names the handle and the row, so
  the person who signs reads for whom, and a signature is worth nothing in another account or after the key is
  removed. Its namespace, `key@empireo.studio`, is not the one of snapshots.
- **One account at a time holds a verified key**, by a partial unique index.
- **Verifying and removing take effect at once** on what is already indexed.
- **The GitHub import reads only the login the person signs in with**, and its keys are verified like the others:
  GitHub does not ask for a proof either.
- **Keys listed before this decision are unverified**, and the names they gave were cleared.

## Consequences

- Everyone signs once per key before their name appears again.
- Only `ssh-ed25519` can be verified. It is the only type the protocol's SDK checks in snapshots.
- Someone who loses access to the account that holds their key has to ask us to free it.

## What was rejected

- **Trusting GitHub's list.** It shows who published a key, not who holds it.
- **Letting the newest proof win.** Two accounts with the same private key would take the name from each other.
