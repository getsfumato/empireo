import type { ReactNode } from "react";

/** The overview when the repository has no head yet. The title and the body are resolved strings. */
export function EmptyBrain({ title, body, extra }: { title: string; body: ReactNode; extra?: ReactNode }) {
  return (
    <div className="empty">
      <h2 className="sc">{title}</h2>
      <p className="read">{body}</p>
      {extra}
    </div>
  );
}
