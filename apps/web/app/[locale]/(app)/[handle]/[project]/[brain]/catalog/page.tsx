import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { Digest } from "@/components/Digest";
import { LinkPending } from "@/components/LinkPending";
import { NotInstalledNote } from "@/components/NotInstalledNote";
import { Link } from "@/i18n/navigation";
import { brainApi } from "@/lib/api-path";
import { kb, short, sourceName, type BlockRow, type CatalogClassOut, type CatalogOut } from "@/lib/api";
import { getBrain } from "@/lib/brains";
import { getCatalog, getCatalogClass, NotInstalled } from "@/lib/reader";
import { atTag } from "@/lib/format";

export async function generateMetadata({ params }: PageProps<"/[locale]/[handle]/[project]/[brain]/catalog">): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "Brain.tabs" });
  return { title: t("catalog") };
}

/** Classifications are semantic blocks: a scheme is an axis, a class a node, a placement files a source. The axes
 * stand on the left; the sources of the chosen class fill the box beside them. */
export default async function CatalogPage({ params, searchParams }: PageProps<"/[locale]/[handle]/[project]/[brain]/catalog">) {
  const { locale, handle, project, brain } = await params;
  const query = await searchParams;
  setRequestLocale(locale);
  const tag = typeof query.tag === "string" ? query.tag : undefined;
  const data = await getBrain(handle, project, brain, tag);
  const t = await getTranslations("Catalog");
  const tb = await getTranslations("Brain");
  const base = `/${handle}/${project}/${brain}`;
  const apiPath = brainApi(handle, project, brain);
  const chosen = typeof query.class === "string" ? query.class : null;
  let catalog: CatalogOut | null = null;
  let klass: CatalogClassOut | null = null;
  let state: string | null = null;
  if (data.head) {
    try {
      catalog = await getCatalog(apiPath, tag);
      if (chosen) klass = await getCatalogClass(apiPath, chosen, tag);
    } catch (err) {
      if (err instanceof NotInstalled) state = err.state;
      else throw err;
    }
  }
  const chosenScheme = catalog?.schemes.find((s) => s.classes.some((c) => c.reference === chosen)) ?? null;
  const chosenClass = chosenScheme?.classes.find((c) => c.reference === chosen) ?? null;
  // unclassified sources arrive as ids or as rows, depending on the runtime's version
  const unclassified = (catalog?.unclassified ?? []).map((u) =>
    typeof u === "string"
      ? { id: u, name: null as string | null, media: null as string | null }
      : { id: String((u as Partial<BlockRow>).block_id ?? ""), name: sourceName(u as BlockRow), media: (u as Partial<BlockRow>).media_type ?? null },
  ).filter((u) => u.id);

  return (
    <main id="main" className="forge wide norail">
      <div className="content">
        <header className="pagehead">
          <div>
            <h2 className="title">{tb("tabs.catalog")}</h2>
            <p className="read">{t("lede")}</p>
          </div>
        </header>
        {state !== null ? (
          <NotInstalledNote state={state} />
        ) : catalog ? (
          <div className="catalog">
            <nav className="axes" aria-label={t("schemes")}>
              {catalog.schemes.map((s) => (
                <section key={s.name}>
                  <h2>
                    {s.name} · {t("classesCount", { n: s.classes.length })}
                  </h2>
                  <ul>
                    {s.classes.map((c) => (
                      <li key={c.reference}>
                        <Link href={atTag(`${base}/catalog`, tag, { class: c.reference })} aria-current={c.reference === chosen ? "true" : undefined}>
                          <span>{c.label}</span>
                          <span className="num">{c.source_count ?? c.sources?.length ?? c.direct_sources?.length ?? 0}</span>
                          <LinkPending />
                        </Link>
                      </li>
                    ))}
                  </ul>
                </section>
              ))}
              {unclassified.length ? (
                <section>
                  <h2>
                    {t("unclassified")} · {unclassified.length}
                  </h2>
                  <ul>
                    {unclassified.map((u) => (
                      <li key={u.id}>
                        <Link href={atTag(`${base}/blocks/${u.id}`, tag)}>
                          <span className="src">
                            {u.name ? <span className="wrap">{u.name}</span> : null}
                            <span className="small muted">
                              {u.media ? `${u.media} · ` : ""}
                              <span className="digest" title={u.id}>
                                {short(u.id, 8)}…
                              </span>
                            </span>
                          </span>
                        </Link>
                      </li>
                    ))}
                  </ul>
                </section>
              ) : null}
            </nav>
            {chosenClass && klass ? (
              <section className="box" aria-labelledby="class-h">
                <header>
                  <b id="class-h">
                    {chosenScheme?.name ?? chosenClass.scheme} / {chosenClass.label}
                  </b>
                  <span className="muted">{t("sourcesCount", { n: klass.source_rows.length })}</span>
                  <span className="push">
                    <Digest value={chosenClass.class_id} n={12} />
                  </span>
                </header>
                <div className="scroll">
                  <table className="tbl">
                    <thead>
                      <tr>
                        <th scope="col">{t("source")}</th>
                        <th scope="col" className="c-kind">
                          {t("media")}
                        </th>
                        <th scope="col" className="num">
                          {t("size")}
                        </th>
                        <th scope="col" className="c-id">
                          {t("id")}
                        </th>
                      </tr>
                    </thead>
                    <tbody>
                      {klass.source_rows.map((r) => (
                        <tr key={r.block_id}>
                          <td className="t">
                            <Link href={atTag(`${base}/blocks/${r.block_id}`, tag)}>{sourceName(r) ?? r.media_type ?? short(r.block_id)}</Link>
                            {r.origin && r.origin !== sourceName(r) ? <span className="detail origin">{r.origin.length > 70 ? r.origin.slice(0, 70) + "…" : r.origin}</span> : null}
                            <span className="rowmeta">
                              <span>{r.media_type ?? "—"}</span>
                              <Digest value={r.block_id} n={8} />
                            </span>
                          </td>
                          <td className="c-kind muted">
                            <span className="media" title={r.media_type ?? undefined}>
                              {r.media_type ?? "—"}
                            </span>
                          </td>
                          <td className="num">{kb(r.size, locale)}</td>
                          <td className="c-id">
                            <Digest value={r.block_id} n={8} />
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            ) : (
              <p className="notice">
                {t("pick")}
                {typeof catalog.source_count === "number" ? ` · ${t("sourcesCount", { n: catalog.source_count })}` : ""}
              </p>
            )}
          </div>
        ) : (
          <p className="notice">{tb("emptyTitle")}</p>
        )}
      </div>
    </main>
  );
}
