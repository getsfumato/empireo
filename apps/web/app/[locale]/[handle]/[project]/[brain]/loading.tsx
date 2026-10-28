import { getTranslations } from "next-intl/server";

/** While a brain page reads the registry or the install: the folio's own frame in hairlines, no spinner. */
export default async function BrainLoading() {
  const t = await getTranslations("Brain");
  return (
    <main id="main" className="folio" aria-busy="true">
      <div className="margin" />
      <div className="text skeleton" role="status">
        <span className="sr">{t("loading")}</span>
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
