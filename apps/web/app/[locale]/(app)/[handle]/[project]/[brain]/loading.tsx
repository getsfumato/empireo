import { getTranslations } from "next-intl/server";

import { Orbit } from "@/components/brand/Orbit";

const ROWS = [0, 1, 2, 3, 4];
/** The rail's three sections, each a heading and three lines of these widths. */
const RAIL = [
  ["w90", "w70", "w40"],
  ["w60", "w80", "w50"],
  ["w40", "w30", "w20"],
];

/** While a brain page reads the registry or the install: the shape of the page under the tabs, in skeletons, and one
 * line saying what is happening. It states nothing about the brain: no name, no count, no verdict. */
export default async function BrainLoading() {
  const t = await getTranslations("Brain");
  const stamp = (
    <div className="stamp">
      <span className="sk w16" />
      <span className="sk w12 seal" />
      <span className="sk w70 why" />
    </div>
  );
  return (
    <main id="main" className="forge">
      <div className="content">
        <section className="headbar" aria-busy="true">
          <div className="who">
            <span className="sk circle" />
            <span className="sk w12" />
            <span className="sk w20" />
            <span className="sk w30" />
          </div>
          <div className="stamps">
            {stamp}
            {stamp}
          </div>
        </section>
        <section className="box" aria-busy="true">
          <header>
            <span className="sk w12" />
            <span className="sk w20" />
          </header>
          {ROWS.map((i) => (
            <div className="skrow" key={i}>
              <span className="sk w30" />
              <span className="sk w8" />
              <span className="sk w16" />
              <span className="sk w20" />
            </div>
          ))}
        </section>
        <p className="installing" role="status">
          <Orbit size={26} label={t("loading")} />
          <span>{t("loading")}</span>
        </p>
      </div>
      <aside className="rail" aria-hidden="true">
        {RAIL.map((lines, i) => (
          <section key={i} aria-busy="true">
            <span className="sk w30 h" />
            {lines.map((w) => (
              <span className={`sk ${w}`} key={w} />
            ))}
          </section>
        ))}
      </aside>
    </main>
  );
}
