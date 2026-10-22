/** One of the two verdict seals: the kind, the verdict word in an outlined box, and the reason beside it. */
export function Stamp({ kind, label, verdict, why }: { kind: "ok" | "warn" | "bad"; label: string; verdict: string; why: string }) {
  return (
    <div className={`stamp ${kind}`}>
      <span className="k">{label}</span>
      <span className="seal">{verdict}</span>
      <p className="why">{why}</p>
    </div>
  );
}
