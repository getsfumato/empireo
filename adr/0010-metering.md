# ADR-0010 — Measure usage before pricing

Proposed for #50, #51 and #73. Record events in PostgreSQL in the transaction
that observes the action. A unique external id makes retries safe. Export only
eligible events when explicitly enabled. Polar's real server goes with
EMPIREO_ENV=production and its sandbox with everything else; each refuses to
start the other way round (decided 2027-01-01, it was sandbox only). Missing costs are unknown and must
not be interpreted as free. Record provider, unit and effective rate version
with each priced event. Use owner attribution even if another member initiates
the action.

| Meter | Source and unit | Treatment |
| --- | --- | --- |
| registry.storage_snapshot | Distinct OCI digests per owner, daily bytes | Average snapshots, storage rate |
| registry.egress | Blob pull authorization, bytes | Private eligible, public absorbed, provider transfer rate |
| registry.branches | Unique br.* tags per brain | Gauge only, zero direct charge |
| runtime.query | Completed gateway request | Remote usage, CPU time |
| runtime.ingest | Job items, pages or audio minutes by item type | Remote usage, worker time |
| runtime.embedding_tokens | Encoder input tokens | Remote usage, provider rate |
| runtime.asr_seconds | Audio duration once per job | Remote ASR add-on only |

Blob notifications represent authorized bytes. Deduplicate the event id and
the repository, digest, actor and UTC ten-minute bucket. Never dispatch a
pull to indexing. Exclude external brains. Reconcile with provider totals.

The plan catalogue has registry and remote-runtime products. Per-account
entitlements hold plan, source and capabilities. Seed from reviewed limits
in #75. Capabilities cover storage, private and total brains, maximum brain
size, media size, duration, pixels and pages, branch quota, retention, egress,
concurrency, remote runtime, ingestion, ASR minutes, embedding tokens and
closed-model opt-in. When billing is off, leave existing access unchanged.
Count only br.* and warn on excess. Preserve latest and never delete shared
manifest digests. The registry cannot enforce per-tag limits in its tokens.

Use docs/price.py with the example dataset to test sensitivity. Replace
illustrative rates with dated provider measurements from #59 and #77 before
making pricing decisions. The model includes public traffic as a cost.
