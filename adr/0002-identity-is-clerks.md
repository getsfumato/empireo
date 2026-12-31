# ADR-0002: Identity is Clerk's; the handle, keys and tokens are ours

**Decision status:** Accepted, 2026-10-21.

## Context

empireo needs sign-in with GitHub, Google and passkeys from the first day, and nothing about sessions, password
resets or OAuth flows is specific to a forge for brains. What is specific is the handle (a registry namespace and
a trust-root subject), the SSH keys that sign snapshots, and the credentials the CLI presents to the registry.

## Decision

- **Clerk owns identity.** The web uses `@clerk/nextjs` (`<SignIn/>`, `clerkMiddleware` wrapping next-intl). The
  API has no login route: it verifies Clerk's session JWT itself, RS256 against the instance JWKS (cached, refetched
  on an unknown `kid` at most once per 30 seconds, keeping the cached keys if a refresh fails), issuer derived from
  the publishable key, `azp` checked against an allow-list. No call to Clerk on the hot path.
- **Users are created by Clerk's webhook** (`POST /hooks/clerk`, Svix-verified), or from the Backend API the first
  time a session arrives before the webhook.
- **empireo keeps what the protocol needs:** the handle (chosen once, a valid OCI path component), SSH public keys
  fingerprinted exactly as `ssh-keygen -l -E sha256`, and personal access tokens (shown once, stored as SHA-256)
  that the CLI uses as a registry password.

## Consequences

- No credential for signing in is ever stored by empireo.
- A Clerk outage blocks sign-in but not anonymous reads of public brains, nor the registry (which authenticates PATs).
- The handle cannot follow a Clerk username change: it names repositories and trust-root subjects, which are
  content-addressed elsewhere.

## What was rejected

- **Our own OAuth with GitHub and Google.** Weeks of security-sensitive work that adds nothing to the product.
- **Passing Clerk sessions to the registry.** The CLI cannot hold a browser session; PATs are what `docker`-style
  clients expect.
- **Auth0 or WorkOS AuthKit.** Equivalent (same JWT + JWKS pattern) and still an option; Clerk had the best
  Next.js integration and passkeys without extra setup.
