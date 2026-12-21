import Link from "next/link";
import type { ReactNode } from "react";

import { Lockup } from "./brand/Mark";
import { Plate } from "./Plate";

/** The last frame, for when the app's own frame is not there: an address no route matches (global-not-found) or a
 * failure in the root layout itself (global-error). With no locale and no messages to read, it says its line in both
 * languages and offers the way home; `action` adds the one thing worth trying. Same look as LonePage. */
export function BarePage({ state, en, es, action }: { state: "lost" | "off"; en: { title: string; body: string }; es: { title: string; body: string }; action?: ReactNode }) {
  return (
    <div className="ui app">
      <header className="top">
        <Link className="wordmark" href="/" aria-label="Empireo">
          <Lockup />
        </Link>
      </header>
      <main id="main" className="lone">
        <Plate state={state} />
        <h1>{en.title}</h1>
        <p className="read">{en.body}</p>
        <p className="read muted" lang="es">
          {es.title}. {es.body}
        </p>
        <div className="formrow">
          {action}
          <Link className={action ? "btn ghost" : "btn"} href="/">
            Empireo
          </Link>
        </div>
      </main>
    </div>
  );
}
