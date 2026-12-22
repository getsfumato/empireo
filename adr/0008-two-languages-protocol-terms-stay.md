# ADR-0008: English and Spanish from the first page; protocol terms stay as they are

**Decision status:** Accepted, 2026-10-21.

## Context

The first users write their brains in Spanish and read the protocol's documentation in English. The CLI prints
English terms (`snapshot`, `trust root`, `unsigned`, `canonical`), and a page that translated them would stop
matching what the terminal says.

## Decision

- **`next-intl` with a `[locale]` segment**, `en` and `es`, from the first route. Every string lives in
  `apps/web/messages/{en,es}.json`; Clerk's components use its Spanish localization.
- **Interface language is translated** (tabs, headings, reasons, remedies, errors). **Protocol terms are not**:
  module names, authenticity states, `snapshot`, `trust root`, `Merkle root`, `scope`, digests and commands, and
  the CLI's verbs where a control names one (the brain's **Pull** button copies `vitruvio dist pull`).
- **Technical words that are not protocol terms are translated** like any other interface word: registry
  (registro), tag (etiqueta), branch (rama), fingerprint (huella), subject (sujeto), owner (dueño), and the
  project roles. The catalog's record names (`scheme`, `class`, `placement`) and verdict statuses are protocol
  terms. A protocol word that stands on its own (a seal, a chip, a status, a glossary anchor) is marked
  `lang="en"`, so a screen reader says it as English; inside a sentence it reads as a loanword.

## Consequences

- A Spanish page reads naturally and still matches the CLI word for word where it matters.
- Every new string is written twice. The message files are not typed yet, so a key missing in one language shows
  as its path at runtime rather than failing the build; keeping both files in step is part of review.

## What was rejected

- **English only for the POC.** Retrofitting i18n after the routes exist means touching every page twice.
- **Translating protocol terms.** "Raíz de confianza" or "sin firmar" would not match `vitruvio auth status`.
