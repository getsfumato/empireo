# ADR-0019 — Drafts are published beside the brain, with a token that lasts as long as the job

Proposed for #162. It fills in the restricted destination that ADR-0013 asks of a draft write, and makes one exception
to ADR-0012.

## Where a draft goes

A draft job reads the brain and publishes `ingest-<job>` to `<handle>/<project>-<brain>-draft`. It never writes to the
brain, and the draft is unsigned: a person reviews it and signs it on their own machine.

- The name is given out with the first draft, in `repository_names`, and is never given out again. A brain that already
  spells it keeps it, and the other one is refused with 409 `repository_taken`.
- Nothing is copied to it beforehand. The job reads the real repository.
- What it stores counts for the owner (ADR-0016). At the limit of the plan a draft is refused with 402 `storage_limit`,
  as a push would be.
- It goes with its brain (ADR-0017), an hour later than the rest: a job may still be publishing.
- No account gets a token for it yet. Reading a draft is part of #47.

## Two tokens

The runtime gets a token to pull from the brain and another to pull from and push to the draft repository. Neither
does what the other does.

Each lasts an hour, not a minute. The runtime presents the token it was given for as long as the job waits and runs, so
with a minute no job longer than that could publish. The proxy accepts it only for the subject `empireo/drafts`, which
no handle spells and only this API signs. `EMPIREO_DRAFT_TOKEN_TTL_SECONDS` makes it shorter.

A job that outlives its tokens fails with `CREDENTIAL_EXPIRED`. Submitting it again sends new ones, after checking
again who asks, and the same job starts over.

## Consequences

- Taking somebody out of a project does not stop a job they already sent: it may read that brain for an hour more. The
  tokens stay between this API and the private runtime, and its result is out of that person's reach.
- A job that needs more than an hour of work cannot finish. The inputs accepted today are text and PDF.

## What was rejected

- **Tokens of a minute, renewed while the job runs.** The worker uses the ones it had when it took the job.
- **Drafts in the brain's own repository.** A token cannot be limited to a tag (ADR-0003), so it could replace `latest`.
