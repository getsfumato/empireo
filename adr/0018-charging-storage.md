# ADR-0018 — Storage over a paid plan is charged by the day

Proposed for the rest of #51. It changes ADR-0010, which would have averaged the daily snapshots.

## Decision

- Once a day, with the day's count (ADR-0016), an account whose plan is paid at Polar gets one more row in the ledger if it
  holds more than the plan includes: `registry.storage_over`, in MiB-months. A GB over for a whole month adds up to 1,024;
  for one day, to 1,024 divided by the days of that month. It is rounded down.
- An hourly job sends the rows to Polar. Each has an external id made of the account and the day, and Polar skips one it
  already has, so sending it again charges nothing.
- Polar sums them in a meter and multiplies by the price: $0.05 per GB-month, from `plans.json`. Whole numbers, because a
  sum of fractions drifts, and MiB because $0.05 per GB is then an exact price per unit.
- It is charged every month, on yearly plans too. The yearly product has a monthly meter cycle.
- `EMPIREO_POLAR_STORAGE_METER` turns it on. Without it no row is written, so nothing from before can be charged later.
- A plan given by hand is never charged.
- Every morning a job compares a week of the ledger with the meter and logs any difference.

`python -m empireo_api.users.polar_catalogue` makes the meter and the prices, and changes nothing when repeated.

## Why not the average

`avg` over a billing period charges somebody who went over on the only day it saw as if it had been the whole month. A sum
of days charges the days there were, and a day that was not counted is free instead of changing the others.

## Consequences

- A day is one count, the last one when the day begins (UTC), at most a day old. With an older one the day is free. What is pushed and deleted within a day may cost nothing.
- Going over is not capped. The billing page says how much is over and what it costs.
- Rows of the last hours before a subscription ends at once may reach Polar late, and are not charged.
- A day that could not be sent within 30 days is not charged.
- An account that subscribed before the product had the price is not charged for storage: Polar keeps its old prices, and
  `subscriptions.metered` says which ones have it.
- A replaced product stays in `EMPIREO_POLAR_RETIRED_PRODUCTS`. A payment page open since before would otherwise take the
  money and give no plan.

## What was rejected

- **Counting in Empireo and creating invoices.** Polar is the seller (ADR-0010) and already closes periods and retries.
- **Fractions of a GB as quantities.** Nobody could check an invoice against the ledger to the last digit.
