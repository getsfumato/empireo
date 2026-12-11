import type { BrainOut } from "@/lib/api";
import { authenticityOf, integrityOf } from "@/lib/brains";
import { glossTerms } from "@/lib/glossary";
import { overviewAuthenticityWhy, stateKey } from "@/lib/stamps";

import { authKind } from "./Chip";
import { Stamp } from "./Stamp";

export type VerdictCopy = {
  integrity: string;
  intact: string;
  integrityFailed: string;
  unverified: string;
  intactWhy: (n: number) => string;
  intactWhyUnknown: string;
  integrityFailedWhy: string;
  unverifiedWhy: string;
  authenticity: string;
  state: Record<"authorized" | "unsigned" | "attributable" | "unauthorized" | "unknown", string>;
  overviewWhy: Record<"authorized" | "unsigned" | "attributable" | "unauthorized" | "unknown", string>;
  indexVerdict: string;
};

/** A known block count, preferring the install's own tally. Null when neither side reported one, so the seal does not
 * invent a zero. */
export function blockCount(
  install: { block_count?: number | null } | null | undefined,
  snapshot: { block_count?: number | null } | null | undefined,
): number | null {
  const n = install?.block_count ?? snapshot?.block_count;
  return typeof n === "number" ? n : null;
}

/** The two overview seals, composed once. Integrity is `integrityOf`; authenticity is `authenticityOf`. Neither reads
 * the other's verdict. */
export function VerdictStamps({ data, copy, glossaryBase }: { data: BrainOut; copy: VerdictCopy; glossaryBase?: string }) {
  const integrity = integrityOf(data.install);
  const auth = authenticityOf(data);
  const n = blockCount(data.install, data.snapshot);
  const key = stateKey(auth.state);
  const link = (why: string) => (glossaryBase ? glossTerms(why, glossaryBase, true) : why);
  const integrityWhy =
    integrity.status === "intact"
      ? n === null
        ? copy.intactWhyUnknown
        : copy.intactWhy(n)
      : integrity.status === "failed"
        ? copy.integrityFailedWhy
        : copy.unverifiedWhy;
  return (
    <div className="stamps">
      <Stamp
        kind={integrity.kind}
        label={copy.integrity}
        verdict={integrity.status === "intact" ? copy.intact : integrity.status === "failed" ? copy.integrityFailed : copy.unverified}
        protocol={integrity.status === "unverified" ? undefined : `integrity: ${integrity.status === "intact"}`}
        why={link(integrityWhy)}
      />
      <Stamp
        kind={authKind(auth.state)}
        label={copy.authenticity}
        verdict={copy.state[key]}
        protocol={auth.state}
        why={link(overviewAuthenticityWhy(auth, copy.overviewWhy[key], copy.indexVerdict))}
      />
    </div>
  );
}
