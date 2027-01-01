# Plans

`apps/api/src/empireo_api/plans.json` is the catalogue: prices in USD, limits per month. The API reads it, the web keeps
a copy (`apps/web/lib/plans.json`, a test fails when they differ), and the landing and the billing page show it. A plan
changes by changing the file. One account's limits change with `entitlements.capabilities`, which goes over its plan's.

| Plan | Month | Year | Limits | On sale |
|---|---|---|---|---|
| Free | $0 | $0 | 2 private brains, 1 GB; stops at the limit | yes |
| Registry only | $7 | $70 | Unlimited private brains, 25 GB, 5 branches per brain; $0.05 per GB more | yes |
| Runtime only | $15 | $150 | 10,000 queries, 500 pages, 10M embedding tokens | not on sale |
| Complete | $29 | $290 | Unlimited private brains, 50 GB, 5 branches per brain, images, 25,000 queries, 2,000 pages, 25M tokens, 300 min of audio, 60 of video, 300 OCR pages | not built |
| Audio, over Runtime | +$10 | | 300 min; $0.02 per minute more | not built |
| Audio, video and OCR, over Runtime | +$15 | | 300 min, 60 min, 300 pages; $0.05 per minute of video and $0.015 per OCR page more | not built |
| Dedicated runtime | from $500 | | by contract | by hand |

"On sale" is `available`: the API refuses to start with a Polar product for a plan that is not.

Not decided: the price of extra queries, pages and embedding tokens.

## What is enforced

Storage and private brains are not refused while billing is off. With billing on, an account without a plan has Free, and ADR-0016 applies:

- **Private brains**: one more than the plan includes is refused, on creating it or on making it private.
- **Storage**: Free stops taking pushes when it is full. A paid plan goes on, and what is over is charged as
  below.
- **Branches**: counted and shown, never refused.
- Pulls, structural reads and what is already published are never touched.

Runtime queries against a brain in somebody else's registry need a `runtime` or `complete` entitlement on the
owner, even while billing is off. Free and registry-only accounts receive `402 runtime_plan_required`. Hosted
search and explain stay available without that plan. The brain owner pays: any caller allowed to read a public
or shared brain spends that owner's query allowance. When the owner's plan includes `queries`, Redis reserves
one query before the runtime runs; concurrent requests cannot pass the month's allowance. Every execution that
reaches the runtime consumes quota. A client `Idempotency-Key` does not skip that reservation, because the
query result is not stored. A failed or cancelled query releases the reservation and writes no usage. An
unfinished reservation expires on its own after two minutes. If Redis cannot be reached, the metered call
returns `503 QUOTA_UNAVAILABLE`. Postgres billable query events stay authoritative: Redis only adds live
holds, so a failed Redis commit or a crash after the ledger write cannot give the query back. A reservation
rechecks after taking its hold: it reads live holds, then a fresh Postgres count, so a query that finishes
during another reservation still counts. Usage is committed to Postgres before its hold is dropped.

Pages and embedding tokens are plan limits, but current search, explain and ingestion paths do not report
those quantities. Those meters stay unenforced until a path produces the counts.

External brains, including a temporary Empireo mirror and draft repository, take no hosted storage and
generate no egress events. The `runtime` plan stays `available: false` until Polar has verified monthly and
yearly product IDs for it.

The worker counts storage after each push and once a day, so it has to be running. Deleting a brain frees its storage at
once (ADR-0017).

## Storage over a paid plan

Charged at $0.05 per GB-month (ADR-0018), once Polar has the meter:

```
uv run --project apps/api python -m empireo_api.users.polar_catalogue           # says what is missing
uv run --project apps/api python -m empireo_api.users.polar_catalogue --apply   # makes it
```

It prints the settings to write down, all of them: the meter; the yearly product, which is a new one because Polar cannot
add a monthly cycle to a product that exists; and the one it replaces, which goes on giving its plan. The API and the
worker need them, and a restart. Besides the scopes in
`.env.example`, the token needs `events:write`, `meters:write` and `products:write`. Archive the old yearly product by
hand. Until `EMPIREO_POLAR_STORAGE_METER` is set, storage over the plan is not charged, and the billing page says so. What
went over before that day is never charged.

## What is missing before charging

Real money needs `EMPIREO_ENV=production` and `EMPIREO_POLAR_SERVER=production` together (ADR-0010). Before that:

- Make the products, the meter and its prices at Polar, as above. With no product in the settings the command makes them
  all. Polar has to have approved the organization.
- Turn on the registry's weekly collection (`docs/registry-collection.md`). What no tag reaches is not counted, so without
  it an account can store past its limit by replacing a tag.
- Putting the runtime and complete plans on sale, after Polar has their monthly and yearly products.
  Runtime product IDs are not configured in this repository, so `runtime.available` stays false.

The yearly price is a second product at Polar (`EMPIREO_POLAR_YEARLY_PRODUCTS`). A plan without one is sold by the month.
