import { getTranslations } from "next-intl/server";
import type { ReactNode } from "react";

import { Orbit } from "./brand/Orbit";

/** The pieces a page's skeleton is drawn from. A skeleton has the shape of the page that is coming and states nothing
 * about it: no name, no count, no verdict. */

const each = (n: number) => Array.from({ length: n }, (_, i) => i);

/** The one line that says something is being read; the rest of a skeleton is hidden from a screen reader. */
export async function LoadingLine({ brain = false }: { brain?: boolean }) {
  const text = brain ? (await getTranslations("Brain"))("loading") : (await getTranslations("Common"))("loading");
  return (
    <p className="installing" role="status">
      <Orbit size={26} label="" />
      <span>{text}</span>
    </p>
  );
}

/** A page's title and its sentence; `action` keeps the place of the button beside them. */
export function SkHead({ action = false }: { action?: boolean }) {
  return (
    <div className="pagehead" aria-hidden="true">
      <div className="skhead">
        <span className="sk title-sk" />
        <span className="sk w70" />
      </div>
      {action ? <span className="sk btn-sk" /> : null}
    </div>
  );
}

/** A box of rows: a table, a list of brains, a list of keys. */
export function SkBox({ rows = 5, cols = ["w30", "w8", "w16", "w20"] }: { rows?: number; cols?: string[] }) {
  return (
    <div className="box" aria-hidden="true">
      <header>
        <span className="sk w12" />
        <span className="sk w20" />
      </header>
      {each(rows).map((i) => (
        <div className="skrow" key={i}>
          {cols.map((width, j) => (
            <span className={`sk ${width}`} key={j} />
          ))}
        </div>
      ))}
    </div>
  );
}

/** Fields with their labels, and the button that sends them. */
export function SkForm({ fields = 3 }: { fields?: number }) {
  return (
    <div className="form" aria-hidden="true">
      {each(fields).map((i) => (
        <div className="field" key={i}>
          <span className="sk w16" />
          <span className="sk input-sk" />
        </div>
      ))}
      <span className="sk btn-sk" />
    </div>
  );
}

/** Entries down a line or a list: snapshots, proposals, matches. */
export function SkList({ rows = 5 }: { rows?: number }) {
  return (
    <div className="sklist" aria-hidden="true">
      {each(rows).map((i) => (
        <div key={i}>
          <span className="sk w20" />
          <span className="sk w60" />
          <span className="sk w40" />
        </div>
      ))}
    </div>
  );
}

const LINES = [
  ["w90", "w70", "w40"],
  ["w60", "w80", "w50"],
  ["w40", "w30", "w20"],
];

export function SkRail({ sections = 2 }: { sections?: number }) {
  return (
    <aside className="rail" aria-hidden="true">
      {LINES.slice(0, sections).map((lines, i) => (
        <section key={i}>
          <span className="sk w30 h" />
          {lines.map((width) => (
            <span className={`sk ${width}`} key={width} />
          ))}
        </section>
      ))}
    </aside>
  );
}

/** A whole page while it loads: `className` is the page's own frame, so nothing moves when it arrives. */
export function SkPage({ className = "forge", rail = 2, brain = false, children }: { className?: string; rail?: number; brain?: boolean; children: ReactNode }) {
  return (
    <main id="main" className={`${className} loading`} aria-busy="true">
      <div className="content">
        {children}
        <LoadingLine brain={brain} />
      </div>
      {rail ? <SkRail sections={rail} /> : null}
    </main>
  );
}
