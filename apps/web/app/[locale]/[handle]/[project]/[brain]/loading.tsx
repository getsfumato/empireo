import { getTranslations } from "next-intl/server";

/** While a brain page reads the registry or the install: the folio's own frame in hairlines and one line saying what
 * is happening. Nothing moves (the Copied Rule). */
export default async function BrainLoading() {
  const t = await getTranslations("Brain");
  return (
    <main id="main" className="folio" aria-busy="true">
      <div className="margin">
        {/* the plate's place, held empty: each tab draws its own plate */}
        <div className="motif-wrap skeleton-plate" aria-hidden="true" />
      </div>
      <div className="text skeleton" role="status">
        <p className="muted">{t("loading")}</p>
        <span className="bone h" />
        <span className="bone" />
        <span className="bone short" />
        <span className="bone block" />
      </div>
      <aside className="gloss skeleton" aria-hidden="true">
        <span className="bone short" />
        <span className="bone" />
        <span className="bone" />
      </aside>
    </main>
  );
}
