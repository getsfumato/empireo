import type { ReactNode } from "react";

import { Link } from "@/i18n/navigation";

/** A page outside a brain: one text column, a running head that is only a name, a retry, and the way back.
 * No stack, no digest, no canto. */
export function NoticeFolio({
  runningHead,
  title,
  body,
  retryLabel,
  onRetry,
  projectsLabel,
}: {
  runningHead: string;
  title: string;
  body: ReactNode;
  retryLabel: string;
  onRetry: () => void;
  projectsLabel: string;
}) {
  return (
    <main id="main" className="folio one">
      <div className="text">
        <div className="runhead">
          <b>{runningHead}</b>
        </div>
        <div className="entry">
          <h1>{title}</h1>
          <p className="read">{body}</p>
        </div>
        <div className="line">
          <button className="btn" type="button" onClick={onRetry}>
            {retryLabel}
          </button>
          <Link href="/projects">{projectsLabel}</Link>
        </div>
      </div>
    </main>
  );
}
