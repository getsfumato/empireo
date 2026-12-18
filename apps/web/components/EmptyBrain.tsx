import type { ReactNode } from "react";

import { Plate } from "./Plate";

/** A page with nothing to show yet: what is missing, why, and the one thing that fills it. */
export function EmptyBrain({ title, body, extra }: { title: string; body: ReactNode; extra?: ReactNode }) {
  return (
    <div className="emptystate">
      <Plate state="void" />
      <h2 className="title">{title}</h2>
      <p className="read">{body}</p>
      {extra}
    </div>
  );
}
