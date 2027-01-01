# ADR-0009 — Portable registry and private object storage

Proposed for #58, #54, #61 and #62. Local Compose is the development target.
Cloudflare R2 Standard is the first production target, in the owner's account.
Validate automatic placement against enam in #59 before choosing placement.

## Boundaries

Distribution owns OCI layers, uploads and redirects. Configure its filesystem
driver locally and its S3 driver in deployment (registry 3.1.x, 16 MiB chunks,
DNS-only registry hostname). Never implement OCI semantics inside the API.
Redirects apply to registry downloads only. Private media has no public endpoint.

The API and workers use a separate object store for verified media. Resolve
backend, endpoint, bucket and scoped credentials at composition time. Persist
only content addresses and portable metadata. Object keys are stable across
providers. The local install and its tombstones determine access before any
shared store lookup. External installs stay local. Reserve independent buckets
and credentials for staging and backups. Multipart and signed upload support
are optional staging capabilities, never requirements on a media reader.
A provider SDK, error type or URL must not cross the adapter boundary.

## Operations

Measure authorized registry bytes from pull events once per event and per
repository/digest/actor/10-minute window. Public downloads are measure-only,
private usage belongs to the owner. Keep rates outside application logic.

Before cutover copy objects by key, verify SHA-256 and size, pause writes,
repeat the delta, switch configuration and validate pull, signatures, access
and seeking. Preserve the old store read-only through acceptance. Roll back
by reconciling new writes and restoring previous configuration. Back up
nightly by copy to a separate R2 bucket, never sync deletions, retain for at
least 30 days and prove restoration before enabling GC. Retain latest, release tags and all
branch heads. A provider switch must pass the same contract tests.

## Backups stay on R2

Decided 2027-01-01. It replaces the copy to a second provider (B2).

The backup bucket has its own token, which neither the registry nor the API
holds, and a 30-day bucket lock: nothing in it can be deleted or overwritten
before then, by a mistake in the collection or by a leaked registry key.
Blobs and media never change, so each is copied once. Tags and links do
change, so they are kept as one archive per day.

Accepted risk: losing the Cloudflare account loses the store and its backup
together. A second provider is the answer if that stops being acceptable, and
takes only another destination in the backup job.
