import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { Digest } from "@/components/Digest";
import { LinkPending } from "@/components/LinkPending";
import { NotInstalledNote } from "@/components/NotInstalledNote";
import { PagerStep } from "@/components/PagerStep";
import { Link } from "@/i18n/navigation";
import { brainApi } from "@/lib/api-path";
import { classSourceCount, kb, short, sourceName, type CatalogOut, type CatalogSourcesOut } from "@/lib/api";
import { getBrain } from "@/lib/brains";
import { CATALOG_OFFSET_MAX, CATALOG_PAGE, getCatalog, getCatalogSources, NotInstalled } from "@/lib/reader";
import { atTag } from "@/lib/format";

export async function generateMetadata({ params }: PageProps<"/[locale]/[handle]/[project]/[brain]/catalog">): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "Brain.tabs" });
  return { title: t("catalog") };
}

function pageOffset(value: string | string[] | undefined): number {
  return typeof value === "string" && /^\d{1,9}$/.test(value) ? Math.min(Number(value), CATALOG_OFFSET_MAX) : 0;
}

function lastPageOffset(matched: number): number {
  if (matched <= 0) return 0;
  return Math.floor((matched - 1) / CATALOG_PAGE) * CATALOG_PAGE;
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
  const membership = query.membership === "direct" ? "direct" : "effective";
  const offset = pageOffset(query.offset);
  const unclassifiedOffset = pageOffset(query.uoffset);
  const catalogHref = (extra: Record<string, string | number | undefined> = {}) =>
    atTag(`${base}/catalog`, tag, {
      class: chosen ?? undefined,
      membership: membership === "direct" ? "direct" : undefined,
      offset: offset || undefined,
      uoffset: unclassifiedOffset || undefined,
      ...extra,
    });
  let catalog: CatalogOut | null = null;
  let sources: CatalogSourcesOut | null = null;
  let unclassifiedPage: CatalogSourcesOut | null = null;
  let unclassifiedFailed = false;
  let state: string | null = null;
  if (data.head) {
    try {
      catalog = await getCatalog(apiPath, tag);
      const unclassifiedCount = catalog.unclassified_count;
      const [classPage, loosePage] = await Promise.all([
        chosen ? getCatalogSources(apiPath, chosen, offset, CATALOG_PAGE, membership, tag) : Promise.resolve(null),
        unclassifiedCount > 0
          ? getCatalogSources(apiPath, null, unclassifiedOffset, CATALOG_PAGE, "unclassified", tag).then(
              (page) => ({ page, failed: false }),
              (err: unknown) => {
                if (err instanceof NotInstalled) throw err;
                return { page: null, failed: true };
              },
            )
          : Promise.resolve({ page: null, failed: false }),
      ]);
      sources = classPage;
      unclassifiedPage = loosePage.page;
      unclassifiedFailed = loosePage.failed;
    } catch (err) {
      if (err instanceof NotInstalled) state = err.state;
      else throw err;
    }
  }
  if (sources && offset > 0 && (sources.matched === 0 || offset >= sources.matched)) {
    redirect(catalogHref({ offset: lastPageOffset(sources.matched) || undefined }));
  }
  if (unclassifiedPage && unclassifiedOffset > 0 && (unclassifiedPage.matched === 0 || unclassifiedOffset >= unclassifiedPage.matched)) {
    redirect(catalogHref({ uoffset: lastPageOffset(unclassifiedPage.matched) || undefined }));
  }
  const chosenScheme = catalog?.schemes.find((s) => s.classes.some((c) => c.reference === chosen)) ?? null;
  const chosenClass = chosenScheme?.classes.find((c) => c.reference === chosen) ?? null;
  const unclassified = (unclassifiedPage?.rows ?? []).map((row) => ({
    id: row.block_id,
    name: sourceName(row),
    media: row.media_type ?? null,
  }));
  const unclassifiedCount = catalog?.unclassified_count ?? 0;
  const unclassifiedMatched = unclassifiedPage?.matched ?? unclassifiedCount;
  const pageHref = (to: number) => catalogHref({ offset: to || undefined });
  const unclassifiedHref = (to: number) => catalogHref({ uoffset: to || undefined });
  const rows = sources?.rows ?? [];
  const matched = sources?.matched ?? 0;
  const hasPrev = offset > 0;
  const hasNext = sources ? offset + rows.length < matched : false;
  const unclassifiedHasPrev = unclassifiedOffset > 0;
  const unclassifiedHasNext = unclassifiedPage ? unclassifiedOffset + unclassified.length < unclassifiedMatched : false;
  const classPastEnd = Boolean(sources && rows.length === 0 && matched > 0);
  const unclassifiedPastEnd = Boolean(unclassifiedPage && unclassified.length === 0 && unclassifiedMatched > 0);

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
                    {s.classes.map((c) => {
                      const count = classSourceCount(c);
                      const label = t("includingSubclasses", { n: count });
                      return (
                        <li key={c.reference}>
                          <Link href={atTag(`${base}/catalog`, tag, { class: c.reference })} aria-current={c.reference === chosen ? "true" : undefined}>
                            <span>{c.label}</span>
                            <span className="num" title={label} aria-label={label}>
                              {count}
                            </span>
                            <LinkPending />
                          </Link>
                        </li>
                      );
                    })}
                  </ul>
                </section>
              ))}
              {unclassifiedCount || unclassifiedFailed ? (
                <section>
                  <h2>
                    {t("unclassified")} · {unclassifiedCount}
                  </h2>
                  {unclassifiedFailed ? (
                    <p className="notice">
                      {t("unclassifiedFailed")}{" "}
                      <Link href={catalogHref()}>{t("retry")}</Link>
                    </p>
                  ) : unclassifiedPastEnd ? (
                    <p className="notice">
                      {t("emptyPage")} <Link href={unclassifiedHref(0)}>{t("firstPage")}</Link>
                    </p>
                  ) : (
                    <>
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
                      {unclassifiedMatched > CATALOG_PAGE ? (
                        <span className="pager">
                          <span>
                            {t("range", {
                              from: unclassifiedMatched === 0 ? 0 : unclassifiedOffset + 1,
                              to: Math.min(unclassifiedOffset + unclassified.length, unclassifiedMatched),
                              total: unclassifiedMatched,
                            })}
                          </span>
                          <PagerStep href={unclassifiedHref(Math.max(0, unclassifiedOffset - CATALOG_PAGE))} label={t("prev")} icon="left" open={unclassifiedHasPrev} />
                          <PagerStep href={unclassifiedHref(unclassifiedOffset + CATALOG_PAGE)} label={t("next")} icon="right" open={unclassifiedHasNext} />
                        </span>
                      ) : null}
                    </>
                  )}
                </section>
              ) : null}
            </nav>
            {chosenClass && sources ? (
              <section className="box" aria-labelledby="class-h">
                <header>
                  <b id="class-h">
                    {chosenScheme?.name ?? chosenClass.scheme} / {chosenClass.label}
                  </b>
                  <span className="muted">{t("sourcesCount", { n: matched })}</span>
                  <span className="seg">
                    <Link href={catalogHref({ membership: undefined, offset: undefined })} aria-current={membership === "effective" ? "true" : undefined}>
                      {t("effective")}
                    </Link>
                    <Link href={catalogHref({ membership: "direct", offset: undefined })} aria-current={membership === "direct" ? "true" : undefined}>
                      {t("direct")}
                    </Link>
                  </span>
                  <span className="pager">
                    <span>{t("range", { from: matched === 0 || rows.length === 0 ? 0 : offset + 1, to: Math.min(offset + rows.length, matched), total: matched })}</span>
                    <PagerStep href={pageHref(Math.max(0, offset - CATALOG_PAGE))} label={t("prev")} icon="left" open={hasPrev} />
                    <PagerStep href={pageHref(offset + CATALOG_PAGE)} label={t("next")} icon="right" open={hasNext} />
                  </span>
                  <span className="push">
                    <Digest value={chosenClass.class_id} n={12} />
                  </span>
                </header>
                {classPastEnd ? (
                  <p className="notice">
                    {t("emptyPage")} <Link href={pageHref(0)}>{t("firstPage")}</Link>
                  </p>
                ) : (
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
                        {rows.map((r) => (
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
                )}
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
