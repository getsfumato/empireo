# Plans

`apps/api/src/empireo_api/plans.json` is the catalogue: prices in USD, limits per month. The API reads it, the web keeps
a copy (`apps/web/lib/plans.json`, a test fails when they differ), and the landing and the billing page show it. A plan
changes by changing the file. One account's limits change with `entitlements.capabilities`, which goes over its plan's.

| Plan | Month | Year | Limits | On sale |
|---|---|---|---|---|
| Free | $0 | $0 | 2 private brains, 1 GB; stops at the limit | yes |
| Registry only | $7 | $70 | Unlimited private brains, 25 GB, 5 branches per brain; $0.05 per GB more | yes |
| Runtime only | $15 | $150 | 10,000 queries, 500 pages, 10M embedding tokens | not built |
| Complete | $29 | $290 | Unlimited private brains, 50 GB, 5 branches per brain, images, 25,000 queries, 2,000 pages, 25M tokens, 300 min of audio, 60 of video, 300 OCR pages | not built |
| Audio, over Runtime | +$10 | | 300 min; $0.02 per minute more | not built |
| Audio, video and OCR, over Runtime | +$15 | | 300 min, 60 min, 300 pages; $0.05 per minute of video and $0.015 per OCR page more | not built |
| Dedicated runtime | from $500 | | by contract | by hand |

"On sale" is `available`: the API refuses to start with a Polar product for a plan that is not.

Not decided: the price of extra queries, pages and embedding tokens.

## What is not enforced

The limits are shown, not applied: nothing is cut at 100% and storage is not measured. Charging stays off, and only
Polar's sandbox is accepted (ADR-0010). Before charging: storage snapshots, the check before each push and query, and usage
events for Polar (#51, #66, #74).

The yearly price is a second product at Polar (`EMPIREO_POLAR_YEARLY_PRODUCTS`). A plan without one is sold by the month.
