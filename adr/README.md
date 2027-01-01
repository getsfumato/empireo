# Architecture decision records

One file per decision, numbered, never edited after acceptance except to mark it superseded. The format follows
`vitruvio/adr`: context, decision, consequences, what was rejected.

| # | Title |
|---|---|
| [0001](0001-commit-policy.md) | Conventional Commits by machine, and no attribution lines |
| [0002](0002-identity-is-clerks.md) | Identity is Clerk's; the handle, keys and tokens are ours |
| [0003](0003-registry-token-auth.md) | A dumb registry with token auth delegated to empireo |
| [0004](0004-registry-clients-per-call.md) | Registry clients are built per call, and never by `login()` |
| [0005](0005-two-level-reader.md) | Read cheaply from the registry; install only to read deeply |
| [0006](0006-proposals-reviewed-here-merged-there.md) | Knowledge proposals are reviewed on the web and merged with the CLI |
| [0007](0007-two-verdicts-that-diagnose.md) | Two verdicts, always apart, and each one says why |
| [0008](0008-two-languages-protocol-terms-stay.md) | English and Spanish from the first page; protocol terms stay as they are |

- [0009 Portable registry and private object storage](0009-portable-storage.md)
- [0010 Measuring usage before pricing](0010-metering.md)
- [0011 The second design system: a forge, drawn first, on Tailwind and shadcn/ui](0011-design-system-v2.md)
- [0012 Strict registry expiry](0012-strict-registry-expiry.md)
- [0013 Structural reads and optional knowledge execution](0013-runtime-boundary.md) (proposed)
- [0014 Closing an account deletes the person and retires the handle](0014-closing-an-account.md) (proposed)
- [0015 A key speaks for an account once it signed for it](0015-a-key-speaks-once-it-signed.md) (proposed)
- [0016 Storage and limits](0016-storage-and-limits.md)
- [0017 Deleting a brain](0017-deleting-a-brain.md)
- [0018 Charging storage](0018-charging-storage.md)
- [0019 Drafts are published beside the brain, with a token that lasts as long as the job](0019-draft-repositories.md) (proposed)
- [0020 One machine per environment, and the web on Vercel](0020-deployment.md)
