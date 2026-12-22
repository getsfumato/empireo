import { stateKey } from "@/lib/stamps";

import { Icon } from "./Icon";

export function Chip({ kind = "", icon, children }: { kind?: "" | "ok" | "warn" | "bad" | "mono"; icon?: string; children: React.ReactNode }) {
  return (
    <span className={`chip ${kind}`.trim()}>
      {icon ? <Icon name={icon} size={13} /> : null}
      {children}
    </span>
  );
}

/** The chip kind for an authenticity state: verdigris for authorized, ochre for the unsigned and attributable, red for
 * unauthorized and anything worse. "unknown" is not a verdict and takes no verdict colour. */
export function authKind(state: string | null | undefined): "" | "ok" | "warn" | "bad" {
  if (state === "authorized") return "ok";
  if (state === "unsigned" || state === "attributable") return "warn";
  if (!state || state === "unknown") return "";
  return "bad";
}

/** An authenticity state as a word. A protocol state stays in English in every locale (ADR-0008) and is marked so a
 * screen reader says it as English; "unknown" is Empireo's own "not judged", translated, with the raw state as title. */
export function StateWord({ state, word }: { state: string | null | undefined; word: string }) {
  return stateKey(state ?? "") === "unknown" ? <span title={state ?? undefined}>{word}</span> : <span lang="en">{word}</span>;
}

/** The chip kind for a block's validation verdict, the same on the block page and in a proposal's verdicts. */
export function verdictKind(status: string | null | undefined): "" | "ok" | "warn" | "bad" {
  if (status === "validated") return "ok";
  if (status === "contradicted" || status === "rejected") return "bad";
  return "warn";
}

/** A proposal's state as a chip: blocked waits on a person (ochre), a failed plan is red, merged is verdigris; the rest
 * are on their way and take no colour. */
export function proposalKind(state: string): "" | "ok" | "warn" | "bad" {
  if (state === "merged") return "ok";
  if (state === "blocked") return "warn";
  if (state === "failed") return "bad";
  return "";
}
