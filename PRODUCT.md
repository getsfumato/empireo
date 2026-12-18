# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

Decided before design: Next.js 16 (App Router, plain CSS, next-intl) for the web, FastAPI for the API, CNCF
distribution as the OCI registry, Postgres, Clerk for identity. Mocks are static HTML under `design/mocks/`
before any product code is written.

## Users

Authors of Boltzmann brains who already publish with the `vitruvio` CLI: students keeping one brain per course,
researchers keeping one per topic, small teams keeping one per client or service. They arrive from a terminal,
after a `vitruvio dist push`, wanting to see what they published the way GitHub shows a repository: what is in it,
whether it verifies, who signed it, what changed. The first user is the maintainer of the `facultad` project
(three course brains published to Docker Hub). Inside the product, readers who only install and query brains are
a later audience. The landing speaks first to teams and their agents: people who want hosted knowledge they can
pull and check (decided December 2026).

## Product Purpose

Empireo is the forge for Boltzmann brains: the place where a brain becomes visible, verifiable and shareable
without leaving the protocol. A user signs in, creates a project, and each brain pushed to Empireo's registry
appears as a repository: its five modules and their Merkle roots, every block with its provenance, the canonical
evidence behind each claim, the catalog's axes, the chain of snapshots, the trust root and the signatures over
each snapshot, and knowledge pull requests offered from other repositories. Brains can be public or private, and
the SSH keys that sign them belong to named people.

Success for the POC: the maintainer pushes a real brain from the CLI, opens it in the browser, and sees the same
verdicts the CLI prints (integrity and authenticity, separately), with every signature attributed to a person.

## Offer

Outside the product, Empireo is brain as a service, and there are three ways to host (decided 2026-12-18). A
brain is the knowledge; a runtime is what takes new knowledge in and answers from it.

1. **Empireo hosts everything**: the brains and the runtime. The customer submits knowledge and queries it over
   the network and runs nothing.
2. **Empireo hosts the brains**: the customer runs the runtime on their own machine, which pulls the brains it
   needs.
3. **Empireo runs the runtime**: the brains stay in the customer's own vault; the customer gives Empireo access
   and Empireo runs a Boltzmann runtime over them.

Each way is a paid tier with its own price; no price is set yet. The landing presents the three and does not name
the CLI or link to its documentation for now. The web app built so far covers the second way (hosted brains, read
in the browser); the hosted runtime of the first and third is not built.

The domain is `empireo.studio`.

## Positioning

A brain is not a repository of files but of evidence and derived knowledge, content-addressed and signed, and
Empireo is the only forge that understands that: it never shows "verified" as one green badge, it never shows a
block without the evidence it cites, and it never lets a proposal be mistaken for the published head. A generic
git forge cannot say any of those things; a generic knowledge base cannot prove any of them.

## Operating Context

- The CLI is the writer. Everything that changes a brain (ingest, sign, merge, push) happens in `vitruvio` on the
  author's machine; the web reads, reviews and attributes. Private keys never reach empireo.
- Reference flow: `vitruvio registry login` with an Empireo personal access token, `vitruvio dist push`, then
  the browser. Pull requests of knowledge are reviewed in the browser and merged with `dist fetch` +
  `reconcile merge` + `dist push`.
- Protocol vocabulary stays in English in both UI languages (`snapshot`, `trust root`, `scope`, `canonical`,
  `attributable`); the surrounding voice is plain and direct (see Brand Commitments).
- Two UI languages from the first screen: English and Spanish.

## Capabilities and Constraints

- Shows, per brain and tag: snapshot digest, modules with block counts and roots, integrity and authenticity as
  two separate verdicts (`authorized | unsigned | attributable | unauthorized`), trust root keys with their
  scopes and governance positions, signatures per snapshot, history as a hash-linked DAG, blocks per module
  with title/detail/kind/subject, provenance records per block, canonical content (PDF, images, markdown,
  text), catalog schemes and classes, search returning an Evidence Bundle (never prose).
- Knowledge pull requests: an offered snapshot from another repository, its per-block verdicts
  (`validated | contradicted | pending_review | rejected`), its common ancestor, what happens to the
  contributor's signature under merge/rebase/squash. Merging happens in the CLI; Empireo closes the PR when the
  head contains the offered snapshot.
- Visibility public/private per brain; project roles owner/maintainer/reader; SSH public keys registered by
  users and matched to trust-root fingerprints ("signed by @handle"); a key nobody registered renders as claimed.
- Constraints: no editing of knowledge in the browser; no merge from the browser in the POC; no organizations
  (handles are people); no cross-brain search in the POC.
- Terminology (fixed by the protocol): brain, module (canonical, episodic, semantic, procedural, provenance),
  block, snapshot, composition, Merkle root, trust root, scope, signature, proposal/offered snapshot, evidence,
  normalized view, catalog (scheme, class, placement).

## Brand Commitments

- Name: **Empireo**, after Dante's Empyrean (Paradiso XXX–XXXIII), the light beyond the spheres. The mark is ten
  points in a triangle, nine paper and one vermilion at the apex; the wordmark is live text beside it, written
  "Empireo" with a capital E, in the interface's own sans (`design/v2/brand`). The name and the mark are the two fixed parts of the identity.
- The interface is simple, at the craft level of opencode and GitHub: one plain sans in sentence case, no
  condensed display type, no capitals for labels, familiar forge patterns (decided 2026-12-18).
- Independent product: not presented as a sub-brand of vitruvio or sfumato; its own identity and typography.
- Voice: **plain and direct**. The Comedy stays in the name, the mark and the art; it is not in the interface.
  No surface is named after a sphere or a canto, no verses are quoted, and protocol terms are never paraphrased.
- Outside the product it is said in three words: **brain as a service**. A brain is knowledge that can be
  shared; it is never called a model.
- Palette is pinned to three images and measured from them, not chosen, and the *Oktubre* cover (Patricio Rey y
  sus Redonditos de Ricota, art by Rocambole) leads: its black is the ground, its paper white and greys are the
  text, its red is committed in three places (the engravings, the primary action, the current tab). Domenico di
  Michelino's *Dante and the Comedy* gives the verdict colours (the verdigris spheres, the ochre trim). The cover
  itself is never reproduced.
- Art is public domain, as SVG in two inks (paper white, red) on black: Gustave Doré's rose (1868) and line
  engravings after Caravaggio. It appears where it says something: the landing and the sign-in, where it is
  printed in the red, and the empty, missing and failed states. Never as decoration on a working screen.
- The interface answers: a press, a load and a verdict each have a motion, short and said once, and all of it is
  off under reduced motion.
- Two verdicts rule: integrity and authenticity are never collapsed into one badge or one color.

## Evidence on Hand

- `design/fixtures/simulacion/`: real JSON envelopes from the author's `simulacion` brain (state, verify, auth
  status, trust root, history with 67 commits, blocks for all five modules, provenance links, catalog, search,
  tags) and one markdown canonical source. All mock data comes from here.
- The Boltzmann Brain paper and the vitruvio documentation (vitruvio.sh/docs) define every term above.
- No customers, testimonials, metrics, pricing or press exist. None may be invented. The landing's example brain
  (`nordia / support / handbook`) is invented and labelled as such; its pricing section shows placeholders
  ("US$ —", "Price to be defined") until real prices are decided.

## Product Principles

1. Evidence before prose: every claim on screen links to the block and the canonical source behind it.
2. Two verdicts, always apart: what the hashes prove and what the signatures prove are different facts.
3. The CLI writes, the web reads: nothing in the browser can change a brain or sign for a person.
4. Protocol words are untranslatable; everything around them may sing.
5. Public read, restricted write: a brain is shareable the moment its author says so, and only then.
