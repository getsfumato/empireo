# ADR-0017 — Deleting a brain deletes its files

Proposed for #26 and #64. It changes ADR-0014, which kept the stored layers of a closed account, and closes the gap that
ADR-0016 leaves in the count.

## Deleting

The owner deletes a brain, or a project with its brains, signed in and typing its name. An access token cannot, nor a
maintainer.

- The rows go at once: the page, its history, signatures and the proposals made to it. What it stored stops counting.
- No token is given for a repository that no brain names. One given before lasts up to a minute.
- The name is not given out again (`repository_names`), as before.
- Ten minutes later the worker takes the tags away. It also deletes the unpacked copy, and the
  documents, images and audio copied from it to the media store. It keeps trying while the registry does
  not answer. Closing an account does the same with all its brains.
- The proposals it made to other brains are closed and lose their plan. A merged one stays as it is.
- A linked brain is only unlinked. Nothing changes in its registry.

## Collecting

The registry's own `garbage-collect --delete-untagged` frees the disk, weekly (`infra/registry/collect.sh`). It keeps
what a tag reaches, signatures included, and deletes everything else: deleted brains, versions a tag no longer points
at, and uploads that never got a manifest. The default is a dry run.

- **No untagged version is kept.** #64 proposed keeping the last N. They are not counted (ADR-0016), so they would be free
  storage. A version worth keeping gets a tag. A brain's history of snapshots travels inside it and is not affected.
- **Pushes wait, reads go on.** A push in progress is made of layers no manifest names yet, which is what is deleted. The
  proxy asks the API about every request, and the API refuses what writes while a lease is held in its database. The
  proxy answers 503. The collection renews the lease and stops if it was lost.
- A push cut in half by a collection fails and can be repeated: the registry refuses a manifest whose layers are gone. With
  a blob descriptor cache it does not, so the script refuses to run with one.

The count and the ledger do not change with a collection: they only ever had what tags reach.

## Consequences

- Until the next collection the files of a deleted brain are on disk, out of everybody's reach. Backups keep them longer.
- Repositories whose brain went before this are not marked. `docs/registry-collection.md` says how to mark them.
- Replacing a tag again and again stores more than the plan allows, for a week at most.

## What was rejected

- **Setting the registry read-only.** It needs a restart, and in Compose the proxy and the API live in its network.
- **Deleting blobs one by one through the API.** It cannot know whether another repository uses them.
