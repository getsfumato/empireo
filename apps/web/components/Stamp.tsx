import type { ReactNode } from "react";

import { glossTerms } from "@/lib/glossary";

/** One of the two verdict seals: the kind, the verdict word in an outlined box, and the reason beside it. The seal word
 * is in the reader's language; `protocol` keeps the exact protocol state in the title and in the group's name, so a
 * screen reader hears it too. When `glossaryBase` is the overview path, Merkle root, scope and claimed in the reason
 * link to that page's glossary. */
export function Stamp({
  kind,
  label,
  verdict,
  protocol,
  why,
  glossaryBase,
}: {
  kind: "" | "ok" | "warn" | "bad";
  label: string;
  verdict: string;
  protocol?: string;
  why: ReactNode;
  glossaryBase?: string;
}) {
  const reason = glossaryBase ? glossTerms(why, glossaryBase) : why;
  return (
    <div className={`stamp ${kind}`.trim()} role="group" aria-label={protocol ? `${label}: ${verdict} (${protocol})` : `${label}: ${verdict}`}>
      <span className="k">{label}</span>
      <span className="seal" title={protocol}>
        {verdict}
      </span>
      <p className="why">{reason}</p>
    </div>
  );
}
