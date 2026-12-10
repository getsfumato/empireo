import { getTranslations } from "next-intl/server";

/** The short glossary at the end of the overview gloss. Each term is a label with an anchor; the phrase is gloss prose.
 * The three terms stay English in both languages. */
export async function Glossary() {
  const t = await getTranslations("Glossary");
  return (
    <section aria-labelledby="glossary-title">
      <h2 id="glossary-title" className="sc">
        {t("title")}
      </h2>
      <dl>
        <dt id="merkle-root" className="term">
          {t("merkleRoot.term")}
        </dt>
        <dd>{t("merkleRoot.phrase")}</dd>
        <dt id="scope" className="term">
          {t("scope.term")}
        </dt>
        <dd>{t("scope.phrase")}</dd>
        <dt id="claimed" className="term">
          {t("claimed.term")}
        </dt>
        <dd>{t("claimed.phrase")}</dd>
      </dl>
    </section>
  );
}
