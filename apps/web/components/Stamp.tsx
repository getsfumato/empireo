import type { ReactNode } from "react";

/** One of the two verdict seals: the kind, the verdict word in an outlined box, and the reason beside it. The seal word
 * is in the reader's language; `protocol` keeps the exact protocol state in the title and in the group's name, so a
 * screen reader hears it too. Glossary links, when a reason needs them, are applied by the caller. */
export function Stamp({ kind, label, verdict, protocol, why }: { kind: "" | "ok" | "warn" | "bad"; label: string; verdict: string; protocol?: string; why: ReactNode }) {
  return (
    <div className={`stamp ${kind}`.trim()} role="group" aria-label={protocol ? `${label}: ${verdict} (${protocol})` : `${label}: ${verdict}`}>
      <span className="k">{label}</span>
      <span className="seal" title={protocol}>
        {verdict}
      </span>
      <p className="why">{why}</p>
    </div>
  );
}
