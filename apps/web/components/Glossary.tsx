import { getTranslations } from "next-intl/server";

import { GLOSSARY_IDS } from "@/lib/glossary";

/** The short glossary at the end of the overview gloss. Each term is a label with an anchor; the phrase is gloss prose.
 * The three terms stay English in both languages, and each anchor can take focus when a link jumps to it. */
export async function Glossary() {
  const t = await getTranslations("Glossary");
  const terms = [
    { id: GLOSSARY_IDS.merkleRoot, term: t("merkleRoot.term"), phrase: t("merkleRoot.phrase") },
    { id: GLOSSARY_IDS.scope, term: t("scope.term"), phrase: t("scope.phrase") },
    { id: GLOSSARY_IDS.claimed, term: t("claimed.term"), phrase: t("claimed.phrase") },
  ] as const;
  return (
    <section className="glossary" aria-labelledby="glossary-title">
      <h2 id="glossary-title" className="sc">
        {t("title")}
      </h2>
      <dl>
        {terms.map(({ id, term, phrase }) => (
          <div key={id}>
            <dt id={id} className="term" tabIndex={-1} lang="en">
              {term}
            </dt>
            <dd>{phrase}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}
