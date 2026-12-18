import type { ReactNode } from "react";

import { Link } from "@/i18n/navigation";

import { Lockup } from "./brand/Mark";
import { Icon } from "./Icon";
import { LangSwitch } from "./LangSwitch";
import { Plate } from "./Plate";

/** A page that stands alone, outside the signed-in frame: an address that leads nowhere (`lost`) or a read that
 * failed (`off`). It draws its own frame and a top bar with only the way home, then says what happened and offers
 * the two ways on: read it again, or go to your projects. The action most likely to help comes first. No stack and
 * no digest. */
export function LonePage({
  state,
  title,
  body,
  retryLabel,
  onRetry,
  projectsLabel,
  note,
}: {
  state: "lost" | "off";
  title: string;
  body: ReactNode;
  retryLabel: string;
  onRetry: () => void;
  projectsLabel: string;
  note?: ReactNode;
}) {
  const retryFirst = state === "off";
  const retry = (
    <button className={retryFirst ? "btn" : "btn ghost"} type="button" onClick={onRetry}>
      <Icon name="history" size={15} />
      <span>{retryLabel}</span>
    </button>
  );
  const projects = (
    <Link className={retryFirst ? "btn ghost" : "btn"} href="/projects">
      {projectsLabel}
    </Link>
  );
  return (
    <div className="ui app">
      <header className="top">
        <Link className="wordmark" href="/" aria-label="Empireo">
          <Lockup />
        </Link>
        <span className="spacer" />
        <LangSwitch />
      </header>
      <main id="main" className="lone">
        <Plate state={state} />
        <h1>{title}</h1>
        <p className="read">{body}</p>
        <div className="formrow">
          {retryFirst ? retry : projects}
          {retryFirst ? projects : retry}
        </div>
        {note ? <p className="muted mono small wrap">{note}</p> : null}
      </main>
    </div>
  );
}
