import type { Metadata } from "next";
import Form from "next/form";
import { notFound } from "next/navigation";
import { getFormatter, getTranslations, setRequestLocale } from "next-intl/server";
import { Fragment } from "react";

import { Chip } from "@/components/Chip";
import { Digest } from "@/components/Digest";
import { Icon } from "@/components/Icon";
import { KeepCurrentInView } from "@/components/KeepCurrentInView";
import { LinkPending } from "@/components/LinkPending";
import { NotInstalledNote } from "@/components/NotInstalledNote";
import { QueryInput } from "@/components/QueryInput";
import { SearchMark } from "@/components/SearchMark";
import { TrustGloss } from "@/components/TrustGloss";
import { Link } from "@/i18n/navigation";
import { brainApi } from "@/lib/api-path";
import { kb, MODULES, short, sourceName, type BlockRow, type BlocksOut } from "@/lib/api";
import { getBrain } from "@/lib/brains";
import { getBlocks, NotInstalled } from "@/lib/reader";
import { atTag } from "@/lib/format";

const LIMIT = 80;

/** What the runtime adds to a row in the modules that have it: semantic and procedural name a subject, and every
 * module that cites counts its evidence. */
type Row = BlockRow & { subject?: string | null; evidence_count?: number | null };

const clip = (text: string, n: number) => (text.length > n ? text.slice(0, n) + "…" : text);

export async function generateMetadata({ params }: PageProps<"/[locale]/[handle]/[project]/[brain]/modules/[type]">): Promise<Metadata> {
  const { type, locale } = await params;
  const t = await getTranslations({ locale, namespace: "Brain.tabs" });
  return { title: `${type} · ${t("modules")}` };
}

/** An address breaks before its "@" when the column is narrow, not one letter from the end. */
const breakable = (id: string) => {
  const at = id.lastIndexOf("@");
  return at > 0 ? (
    <>
      {id.slice(0, at)}
      <wbr />
      {id.slice(at)}
    </>
  ) : (
    id
  );
};

/** A module as a table: the switcher between the five, then every block with its title, kind, who claims it and
 * whether a signature vouches. */
export default async function ModulePage({ params, searchParams }: PageProps<"/[locale]/[handle]/[project]/[brain]/modules/[type]">) {
  const { locale, handle, project, brain, type } = await params;
  const query = await searchParams;
  setRequestLocale(locale);
  const moduleType = MODULES.find((item) => item === type);
  if (!moduleType) notFound();
  const tag = typeof query.tag === "string" ? query.tag : undefined;
  const data = await getBrain(handle, project, brain, tag);
  const t = await getTranslations("Modules");
  const tb = await getTranslations("Brain");
  const format = await getFormatter();
  const base = `/${handle}/${project}/${brain}`;
  const apiPath = brainApi(handle, project, brain);
  // only a whole number is a page; anything else (1.5, -3, words) reads as the first page instead of an API error
  const offset = typeof query.offset === "string" && /^\d{1,9}$/.test(query.offset) ? Number(query.offset) : 0;
  const q = typeof query.q === "string" ? query.q.slice(0, 200) : ""; // the API filters by at most 200 characters
  let blocks: BlocksOut | null = null;
  let state: string | null = null;
  if (data.head) {
    try {
      blocks = await getBlocks(apiPath, type, offset, LIMIT, q, tag);
    } catch (err) {
      if (err instanceof NotInstalled) state = err.state;
      else throw err;
    }
  }
  const summary = data.head?.module_summary ?? {};
  const rows: Row[] = blocks?.rows ?? [];
  const kinds: Record<string, number> = {};
  for (const r of rows) kinds[r.kind ?? "—"] = (kinds[r.kind ?? "—"] ?? 0) + 1;
  const isCanonical = type === "canonical";
  // a column the module does not carry is not drawn empty
  const hasSubject = rows.some((r) => r.subject);
  const hasEvidence = rows.some((r) => typeof r.evidence_count === "number");
  const pageHref = (to: number) => atTag(`${base}/modules/${type}`, tag, { offset: to, q });
  const hasPrev = offset > 0;
  const hasNext = blocks ? offset + rows.length < blocks.matched : false;

  return (
    <main id="main" className="forge">
      <div className="content">
        <nav className="seg" aria-label={tb("tabs.modules")}>
          {MODULES.map((m) => (
            <Link key={m} href={atTag(`${base}/modules/${m}`, tag)} aria-current={m === type ? "page" : undefined}>
              <i className={`sw ${m}`} aria-hidden="true" />
              <span>{m}</span>
              <span className="count">{typeof summary[m]?.block_count === "number" ? format.number(summary[m].block_count) : "—"}</span>
              <LinkPending />
            </Link>
          ))}
          <KeepCurrentInView />
        </nav>
        <header className="pagehead">
          <div>
            <h2 className="title">{type}</h2>
            <p className="read">{tb(`moduleDesc.${moduleType}`)}</p>
          </div>
          {summary[type]?.root ? (
            <p className="meta">
              <span className="muted">{tb("root")}</span> <Digest value={summary[type].root ?? ""} />
              <span className="muted">{t("blocksCount", { n: summary[type].block_count ?? 0 })}</span>
            </p>
          ) : null}
        </header>
        {!data.head ? (
          <p className="notice">{tb("emptyTitle")}</p>
        ) : state !== null ? (
          <NotInstalledNote state={state} />
        ) : blocks ? (
          <>
            <Form className="toolbar" action={`/${locale}${base}/modules/${type}`}>
              <label className="search grow">
                <SearchMark />
                <QueryInput value={q} maxLength={200} placeholder={t("filter")} aria-label={t("filter")} />
                {tag ? <input type="hidden" name="tag" value={tag} /> : null}
              </label>
              <span className="pager">
                <span>{t("range", { from: blocks.matched === 0 ? 0 : offset + 1, to: Math.min(offset + rows.length, blocks.matched), total: blocks.matched })}</span>
                {hasPrev ? (
                  <Link className="btn sm sq" href={pageHref(Math.max(0, offset - LIMIT))} aria-label={t("prev")}>
                    <Icon name="left" size={14} />
                    <LinkPending />
                  </Link>
                ) : (
                  <a className="btn sm sq" role="link" aria-disabled="true" aria-label={t("prev")}>
                    <Icon name="left" size={14} />
                  </a>
                )}
                {hasNext ? (
                  <Link className="btn sm sq" href={pageHref(offset + LIMIT)} aria-label={t("next")}>
                    <Icon name="right" size={14} />
                    <LinkPending />
                  </Link>
                ) : (
                  <a className="btn sm sq" role="link" aria-disabled="true" aria-label={t("next")}>
                    <Icon name="right" size={14} />
                  </a>
                )}
              </span>
            </Form>
            <section className="box" aria-labelledby="blocks-h">
              <header>
                <b id="blocks-h">{t("blocksCount", { n: blocks.matched })}</b>
                <span className="muted">{t("sortedById")}</span>
              </header>
              {rows.length === 0 ? (
                <p className="muted nomatch">{t("none")}</p>
              ) : (
                <div className="scroll">
                  <table className="tbl blocks">
                    <thead>
                      <tr>
                        <th scope="col">{t("title")}</th>
                        <th scope="col" className="c-kind">
                          {isCanonical ? t("media") : t("kind")}
                        </th>
                        {isCanonical ? (
                          <th scope="col" className="num c-ev">
                            {t("size")}
                          </th>
                        ) : null}
                        {hasSubject ? (
                          <th scope="col" className="c-subject">
                            {t("subject")}
                          </th>
                        ) : null}
                        {hasEvidence ? (
                          <th scope="col" className="num c-ev">
                            {t("evidence")}
                          </th>
                        ) : null}
                        <th scope="col" className="c-who">
                          {t("author")}
                        </th>
                        <th scope="col" className="c-id">
                          {t("id")}
                        </th>
                      </tr>
                    </thead>
                    <tbody>
                      {rows.map((r) => {
                        const claim = r.authorship?.claims?.[0];
                        const detail = r.detail ?? "";
                        const name = isCanonical ? (sourceName(r) ?? r.media_type) : r.title === r.block_id ? `${r.kind ?? type} ${short(r.block_id, 8)}` : r.title;
                        const kind = isCanonical ? (
                          <span className="muted">
                            {r.media_type ?? "—"}
                            {r.size ? ` · ${kb(r.size, locale)}` : ""}
                          </span>
                        ) : (
                          <Chip>{r.kind ?? "—"}</Chip>
                        );
                        const verdict = claim?.actor_verified ? (
                          <Chip kind="ok" icon="check">{t("verified")}</Chip>
                        ) : (
                          <Chip kind="warn">
                            <span lang="en">{t("claimed")}</span>
                          </Chip>
                        );
                        const evidence = typeof r.evidence_count === "number" ? r.evidence_count : null;
                        return (
                          <tr key={r.block_id}>
                            <td className="t">
                              <Link href={atTag(`${base}/blocks/${r.block_id}`, tag)}>{name || t("untitled")}</Link>
                              {detail ? <span className="detail">{clip(detail, 132)}</span> : null}
                              {r.origin && r.origin !== detail && r.origin !== name ? <span className="detail origin">{clip(r.origin, 90)}</span> : null}
                              <span className="rowmeta">
                                {kind}
                                {evidence !== null ? <span>{t("evidenceShort", { n: evidence })}</span> : null}
                                {claim ? (
                                  <>
                                    <span className="wrap">{claim.actor?.id ?? "—"}</span>
                                    {verdict}
                                  </>
                                ) : null}
                                <Digest value={r.block_id} n={8} />
                              </span>
                            </td>
                            <td className="c-kind">
                              {isCanonical ? (
                                <span className="muted media" title={r.media_type ?? undefined}>
                                  {r.media_type ?? "—"}
                                </span>
                              ) : (
                                kind
                              )}
                            </td>
                            {isCanonical ? <td className="num c-ev">{kb(r.size, locale)}</td> : null}
                            {hasSubject ? <td className="c-subject">{r.subject || "·"}</td> : null}
                            {hasEvidence ? <td className="num c-ev">{evidence ?? "·"}</td> : null}
                            <td className="c-who">
                              {claim ? (
                                <>
                                  <span className="handle">{breakable(claim.actor?.id ?? "—")}</span>
                                  <span className="detail">{verdict}</span>
                                </>
                              ) : (
                                <span className="muted">·</span>
                              )}
                            </td>
                            <td className="c-id">
                              <Digest value={r.block_id} n={8} />
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          </>
        ) : null}
      </div>
      <aside className="rail">
        {/* a module whose rows carry no kind (the canonical sources, the provenance records) has nothing to count */}
        {blocks && rows.some((r) => r.kind) ? (
          <section>
            <h2>{t("kinds")}</h2>
            <dl className="kv">
              {Object.entries(kinds)
                .sort((a, b) => b[1] - a[1])
                .map(([k, v]) => (
                  <Fragment key={k}>
                    <dt>{k}</dt>
                    <dd className="mono">{v}</dd>
                  </Fragment>
                ))}
            </dl>
            <p className="muted small">{t("ofRows", { n: rows.length })}</p>
          </section>
        ) : null}
        <TrustGloss data={data} />
      </aside>
    </main>
  );
}
