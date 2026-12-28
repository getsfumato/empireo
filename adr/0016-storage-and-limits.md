# ADR-0016 — Count what tags reach, and refuse only what is new

Proposed for #74 and the storage part of #51. It fills in the storage and branch meters of ADR-0010.

## What is counted

A hosted brain occupies every blob its tags reach: manifests, configurations, layers, and the signatures an index refers
to. Per account each digest counts once, as the registry stores it once. Linked brains occupy nothing here.

- Manifests are read as OCI documents, not as brains, so anything that was pushed counts.
- A size is asked of the registry. The one in a manifest is whatever its publisher wrote, and Distribution accepts it.
- What no tag reaches is not counted: it is in no list and its owner cannot remove it. It still takes disk, and can be
  pulled by whoever knows its digest, so replacing `latest` again and again stores more than the limit. Garbage
  collection (#64) closes that, and has to run before billing opens.
- The registry reads field names in any case and accepts documents a stricter parser refuses. The count does as well.
- The alternative was to add up blob notifications. They are lost when the registry restarts, and never go down.

A brain is counted after each push and at least once a day. A count that fails leaves the previous one. An hourly job
writes the day's `registry.storage_snapshot` per account and `registry.branches` per brain once, when every brain of
the account has been counted or in the last hour of the day. The default tag never counts as a branch.

## What is refused

Nothing while billing is off. With it on, an account without an entitlement has the Free plan, a plan that says nothing
of storage or private brains has the Free limits for them, and:

| Limit | At the limit |
| --- | --- |
| Private brains | Creating one, or making one private, answers 402. Those that exist stay. |
| Storage, plan without a price for more (Free) | The registry token leaves out `push`. |
| Storage, paid plan | Pushes go on, and what is over is recorded to be charged. |
| Branches | Nothing is refused. The brain and billing pages say how many there are and how many are included. |

Pulls and reads are never refused and nothing is deleted. The owner's plan decides, whoever pushes.

The storage check is made when a token is asked for, before the size of the push is known, so one push can go past the
limit. The next one is refused. A token already issued lasts up to a minute (ADR-0012).

Branches are only flagged (option b of #74). A token cannot tell a tag from another, so refusing a branch would refuse
the default tag too. A proxy that reads `PUT /manifests/<tag>` could; it is worth adding if the flag is not enough.

## Consequences

- The registry client says it was denied, not why. The brain and billing pages say why.
- An account over its storage cannot make room by itself: brains cannot be deleted yet (#26), nor tags (#112). That is
  needed before billing opens to the public.
- A worker that is not running counts nothing: the last count stands.
- Until usage is sent to Polar (#51), what a paid plan stores over its limit is recorded and not charged.
