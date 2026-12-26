/** Rows of a list while the browser asks for them: the client counterpart of `Skeletons.tsx`, which is the server's. */
export function SkBoxRows({ rows, label }: { rows: number; label: string }) {
  return (
    <div className="items" role="status" aria-label={label}>
      {Array.from({ length: rows }, (_, i) => (
        <div className="skrow" key={i} aria-hidden="true">
          <span className="sk w30" />
          <span className="sk w20" />
        </div>
      ))}
    </div>
  );
}
