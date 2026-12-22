import type { ReactNode } from "react";

/** One of the two verdict seals: the kind, the verdict word in an outlined box, and the reason beside it. A protocol
 * state is shown as the protocol names it (ADR-0008), marked as English; a word of Empireo's own is in the reader's
 * language and keeps the exact protocol value, when there is one, in the title and in the group's name, so a screen
 * reader hears it too. Glossary links, when a reason needs them, are applied by the caller. */
export function Stamp({ kind, label, verdict, protocol, why }: { kind: "" | "ok" | "warn" | "bad"; label: string; verdict: string; protocol?: string; why: ReactNode }) {
  const verbatim = protocol !== undefined && protocol === verdict;
  return (
    <div className={`stamp ${kind}`.trim()} role="group" aria-label={protocol && !verbatim ? `${label}: ${verdict} (${protocol})` : `${label}: ${verdict}`}>
      <span className="k">{label}</span>
      <span className="seal" title={verbatim ? undefined : protocol} lang={verbatim ? "en" : undefined}>
        {verdict}
      </span>
      <p className="why">{why}</p>
    </div>
  );
}
