import { getTranslations, setRequestLocale } from "next-intl/server";

import { NotInstalledNote } from "@/components/NotInstalledNote";
import { Runhead } from "@/components/Runhead";
import { Link } from "@/i18n/navigation";
import { kb, short, type CatalogClassOut, type CatalogOut } from "@/lib/api";
import { getBrain } from "@/lib/brains";
import { getCatalog, getCatalogClass, NotInstalled } from "@/lib/reader";

/** Classifications are semantic blocks: a scheme is an axis, a class a node, a placement files a source. */
export default async function CatalogPage({ params, searchParams }: PageProps<"/[locale]/[handle]/[project]/[brain]/catalog">) {
  const { locale, handle, project, brain } = await params;
  const query = await searchParams;
  setRequestLocale(locale);
  const data = await getBrain(handle, project, brain);
  const t = await getTranslations("Catalog");
  const base = `/${handle}/${project}/${brain}`;
  const apiPath = `/b/${handle}/${project}/${brain}`;
  const chosen = typeof query.class === "string" ? query.class : null;
  let catalog: CatalogOut | null = null;
  let klass: CatalogClassOut | null = null;
  let state: string | null = null;
  if (data.head) {
    try {
      catalog = await getCatalog(apiPath);
      if (chosen) klass = await getCatalogClass(apiPath, chosen);
    } catch (err) {
      if (err instanceof NotInstalled) state = err.state;
      else throw err;
    }
  }
  const chosenScheme = catalog?.schemes.find((s) => s.classes.some((c) => c.reference === chosen)) ?? null;
  const chosenClass = chosenScheme?.classes.find((c) => c.reference === chosen) ?? null;
  // unclassified sources arrive as ids or as rows, depending on the runtime's version
  const unclassified = (catalog?.unclassified ?? []).map((u) =>
    typeof u === "string" ? { id: u, title: null as string | null } : { id: String((u as { block_id?: string }).block_id ?? ""), title: ((u as { title?: string }).title ?? null) as string | null },
  ).filter((u) => u.id);

  return (
    <main id="main" className="folio">
      <div className="margin">
        <Runhead head="PARADISO · X · SOLE" plate="sun" />
      </div>
      <div className="text">
        <div className="entry">
          <h1>{t("schemes")}</h1>
          <p className="read">{t("lede")}</p>
        </div>
        {state !== null ? (
          <NotInstalledNote state={state} />
        ) : catalog ? (
          <div className="axes">
            {catalog.schemes.map((s) => (
              <div className="axis" key={s.name}>
                <h2 className="sc">
                  {s.name} · {s.classes.length} {t("classes")}
                </h2>
                {s.classes.map((c) => (
                  <div className={`cls${c.reference === chosen ? " on" : ""}`} key={c.reference}>
                    <Link href={`${base}/catalog?class=${encodeURIComponent(c.reference)}`}>{c.label}</Link>
                    <span className="n">
                      {c.source_count ?? c.sources?.length ?? c.direct_sources?.length ?? 0} {t("sources")}
                    </span>
                  </div>
                ))}
              </div>
            ))}
            {unclassified.length ? (
              <div className="axis">
                <h2 className="sc">{t("unclassified")}</h2>
                {unclassified.map((u) => (
                  <div className="cls" key={u.id}>
                    <Link href={`${base}/blocks/${u.id}`} className={u.title ? "" : "digest"}>
                      {u.title ?? short(u.id, 16) + "…"}
                    </Link>
                  </div>
                ))}
              </div>
            ) : null}
          </div>
        ) : (
          <p className="muted">—</p>
        )}
      </div>
      <aside className="gloss">
        {chosenClass && klass ? (
          <section>
            <h2 className="sc">
              {chosenScheme?.name ?? chosenClass.scheme} / {chosenClass.label}
            </h2>
            <p className="digest" title={chosenClass.class_id}>
              class {short(chosenClass.class_id)}…
            </p>
            <div className="scroll" style={{ marginTop: ".6rem" }}>
              <table className="tbl">
                <thead>
                  <tr>
                    <th>{t("source")}</th>
                    <th>{t("media")}</th>
                    <th className="num">{t("size")}</th>
                  </tr>
                </thead>
                <tbody>
                  {klass.source_rows.map((r) => (
                    <tr key={r.block_id}>
                      <td className="t">
                        <Link href={`${base}/blocks/${r.block_id}`}>{r.title || short(r.block_id)}</Link>
                        {r.origin ? <span className="detail" style={{ overflowWrap: "anywhere" }}>{r.origin.length > 70 ? r.origin.slice(0, 70) + "…" : r.origin}</span> : null}
                      </td>
                      <td className="muted">{r.media_type ?? "—"}</td>
                      <td className="num">{kb(r.size)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        ) : catalog ? (
          <section>
            <h2 className="sc">{t("pick")}</h2>
            <p className="muted">
              {catalog.source_count ?? 0} {t("sources")}
            </p>
          </section>
        ) : null}
      </aside>
    </main>
  );
}
