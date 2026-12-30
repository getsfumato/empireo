import type { Metadata } from "next";
import Image from "next/image";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { Fragment } from "react";

import { BrainSearch } from "@/components/BrainSearch";
import { Chip } from "@/components/Chip";
import { Digest } from "@/components/Digest";
import { Icon } from "@/components/Icon";
import { NotInstalledNote } from "@/components/NotInstalledNote";
import { Link } from "@/i18n/navigation";
import { brainApi } from "@/lib/api-path";
import { ApiError, MODULES, payloadTitle, short, type SearchMedia, type SearchOut } from "@/lib/api";
import { getBrain } from "@/lib/brains";
import { NotInstalled, search, SearchUnavailable } from "@/lib/reader";
import { atTag } from "@/lib/format";

/** The plan the runtime followed, when it reports one: which indices it consulted in each module. */
type Plan = { intent?: string; signature?: string; indices_consulted?: Record<string, string[]> };

/** Cut at a word, as an excerpt reads. */
const clip = (text: string, n: number) => (text.length <= n ? text : text.slice(0, n).replace(/\s+\S*$/, "") + "…");

const text = (value: unknown) => (typeof value === "string" && value.trim() ? value : null);

const SEARCH_FAILURES = new Set([
  "runtime_plan_required",
  "queries_limit",
  "QUOTA_UNAVAILABLE",
  "EXTERNAL_AUTH_FAILED",
  "EXTERNAL_RATE_LIMITED",
  "REGISTRY_FAILED",
  "MANIFEST_CHANGED",
  "RUNTIME_UNAVAILABLE",
]);

function searchFailure(err: ApiError, t: (key: string) => string): string {
  const detail = (err.body as { detail?: { code?: string } } | null)?.detail;
  const code = typeof detail?.code === "string" ? detail.code : "";
  if (SEARCH_FAILURES.has(code)) return t(`failure.${code}`);
  if (err.status === 402) return t("failure.runtime_plan_required");
  if (err.status >= 500) return t("failure.REGISTRY_FAILED");
  return t("failure.unknown");
}

/** Where a match's evidence opens: the blob itself, at the place the match points to. */
const mediaHref = (apiPath: string, media: SearchMedia, tag?: string) =>
  `/api${apiPath}/content/${encodeURIComponent(media.blob)}?tag=${encodeURIComponent(tag ?? "")}&media_type=${encodeURIComponent(media.media_type)}${fragmentOf(media.fragment)}`;

/** A media fragment comes from the brain's own content: only a `#…` fragment is kept, so it cannot add query
 * parameters to the content address. */
const fragmentOf = (fragment: string | null | undefined) => (fragment && fragment.startsWith("#") ? fragment : "");

export async function generateMetadata({ params, searchParams }: PageProps<"/[locale]/[handle]/[project]/[brain]/search">): Promise<Metadata> {
  const [{ locale }, { q }] = await Promise.all([params, searchParams]);
  const t = await getTranslations({ locale, namespace: "Search" });
  return { title: typeof q === "string" && q.trim() ? t("tabTitle", { q: clip(q.trim(), 60) }) : t("title") };
}

/** Search answers with evidence: every match carries its module, its score, the canonical sources it rests on and
 * whether it verified. The rail says how the answer was reached. */
export default async function SearchPage({ params, searchParams }: PageProps<"/[locale]/[handle]/[project]/[brain]/search">) {
  const { locale, handle, project, brain } = await params;
  const query = await searchParams;
  setRequestLocale(locale);
  const tag = typeof query.tag === "string" ? query.tag : undefined;
  const data = await getBrain(handle, project, brain, tag);
  const t = await getTranslations("Search");
  const tb = await getTranslations("Brain");
  const base = `/${handle}/${project}/${brain}`;
  const apiPath = brainApi(handle, project, brain);
  const q = typeof query.q === "string" ? query.q.trim().slice(0, 500) : ""; // the API searches at most 500 characters
  let result: (SearchOut & { plan?: Plan | null }) | null = null;
  let state: string | null = null;
  let unavailable = false;
  let queryError: string | null = null;
  if (q && data.head) {
    try {
      result = await search(apiPath, q, 20, tag);
    } catch (err) {
      if (err instanceof NotInstalled) state = err.state;
      else if (err instanceof SearchUnavailable) unavailable = true;
      else if (err instanceof ApiError) queryError = searchFailure(err, (key) => t(key as "title"));
      else throw err;
    }
  }

  // the module a reader is sent to filter instead: the one that states things, else the first that holds any
  const summary = data.head?.module_summary ?? {};
  const filterable = (["semantic", ...MODULES] as const).find((m) => summary[m]?.block_count) ?? null;
  const plan = result?.plan ?? null;
  const consulted = Object.entries(plan?.indices_consulted ?? {});

  return (
    <main id="main" className={unavailable ? "forge norail" : "forge"}>
      <div className="content">
        <h2 className="sr">{q && result ? t("heading", { q }) : t("title")}</h2>
        {unavailable ? null : <BrainSearch action={`/${locale}${base}/search`} initial={q} className="search big" shortcut />}
        {queryError ? (
          <div className="emptystate">
            <h3 className="title">{t("queryFailedTitle")}</h3>
            <p className="read">{queryError}</p>
          </div>
        ) : unavailable ? (
          <div className="emptystate">
            <h3 className="title">{t("unavailableTitle")}</h3>
            <p className="read">{data.brain.provider === "hosted" ? t("unavailableHosted") : t("unavailableExternal")}</p>
            <div className="formrow">
              {filterable ? (
                <Link className="btn" href={atTag(`${base}/modules/${filterable}`, tag, { q: q.slice(0, 200) })}>
                  <Icon name="layers" size={15} />
                  <span>{q ? t("filterFor", { module: filterable, q: clip(q, 40) }) : t("filterModules")}</span>
                </Link>
              ) : null}
              <Link className="btn ghost" href={atTag(`${base}/catalog`, tag)}>
                <Icon name="grid" size={15} />
                <span>{t("browseCatalog")}</span>
              </Link>
            </div>
          </div>
        ) : state !== null ? (
          <NotInstalledNote state={state} />
        ) : result ? (
          <>
            <p className="resultline">
              <b>{t("resultsCount", { n: result.matches.length })}</b>
              {result.all_verified ? <Chip kind="ok" icon="check">{t("allVerified")}</Chip> : <Chip kind="warn">{t("notAllVerified")}</Chip>}
            </p>
            {result.matches.length === 0 ? (
              <p className="muted">{t("none")}</p>
            ) : (
              <ol className="results rise">
                {result.matches.map((m) => {
                  const content = (m.content ?? {}) as Record<string, unknown>;
                  const title = payloadTitle(content, short(m.block_id, 16) + "…");
                  const body =
                    m.span?.excerpt ?? text(content.statement) ?? text(content.goal) ?? text(content.label ? content.summary : content.context) ?? text(content.text) ?? "";
                  return (
                    <li key={m.block_id}>
                      <div className="rhead">
                        <Chip>
                          <i className={`sw ${m.memory_type}`} aria-hidden="true" />
                          {m.memory_type}
                        </Chip>
                        {typeof content.kind === "string" ? <Chip>{content.kind}</Chip> : null}
                        <span className="score mono" title={t("score")}>
                          {m.score ?? ""}
                        </span>
                      </div>
                      <Link className="rtitle" href={atTag(`${base}/blocks/${m.block_id}`, tag)}>
                        {title}
                      </Link>
                      {body && body !== title ? <p className="excerpt">{clip(body, 230)}</p> : null}
                      <p className="rmeta">
                        {m.verified ? <Chip kind="ok" icon="check">{t("verified")}</Chip> : <Chip kind="warn">{t("unverified")}</Chip>}
                        <span>{t("sourcesCount", { n: m.sources?.length ?? 0 })}</span>
                        <Digest value={m.block_id} n={8} />
                        {m.media?.length ? (
                          m.media.map((media, index) => (
                            <a className="more" key={`${media.block_id}-${index}`} href={mediaHref(apiPath, media, tag)} target="_blank" rel="noopener">
                              {media.locator ? `${t("openEvidence")} · ${media.locator}` : t("openEvidence")} <Icon name="right" size={13} />
                            </a>
                          ))
                        ) : null}
                        {m.sources?.slice(0, 4).map((source, index) => (
                          <Link className="more" key={source.block_id + index}
                            href={atTag(`${base}/blocks/${source.block_id}`, tag)}>
                            {t("openEvidence")} {index + 1} <Icon name="right" size={13} />
                          </Link>
                        ))}
                      </p>
                      {m.media?.map((media, index) => {
                        const href = mediaHref(apiPath, media, tag);
                        const label = media.locator ? `${t("openEvidence")} · ${media.locator}` : t("openEvidence");
                        return media.media_type.startsWith("audio/") ? (
                          <audio className="preview" key={`${media.block_id}-${index}`} controls preload="none" aria-label={label} src={href} />
                        ) : /^image\/(jpeg|gif|png)$/.test(media.media_type) ? (
                          <a className="preview" key={`${media.block_id}-${index}`} href={href} target="_blank" rel="noopener">
                            <Image src={href} alt={title} fill unoptimized />
                          </a>
                        ) : null;
                      })}
                    </li>
                  );
                })}
              </ol>
            )}
          </>
        ) : q && !data.head ? (
          <p className="notice">{tb("emptyTitle")}</p>
        ) : null}
      </div>
      {unavailable || queryError ? null : (
        <aside className="rail">
          <section>
            <h2>{t("how")}</h2>
            <p className="muted small">{t("lede")}</p>
          </section>
          {result?.verified_against ? (
            <section>
              <h2>{t("verifiedAgainst")}</h2>
              <dl className="kv">
                {Object.entries(result.verified_against).map(([k, v]) => (
                  <Fragment key={k}>
                    <dt>
                      <i className={`sw ${k}`} aria-hidden="true" />
                      {k}
                    </dt>
                    <dd>
                      <Digest value={v} n={10} />
                    </dd>
                  </Fragment>
                ))}
              </dl>
            </section>
          ) : null}
          {plan ? (
            <section>
              <h2>{t("plan")}</h2>
              <dl>
                <dt>{t("intent")}</dt>
                <dd className="mono">{plan.intent ?? "—"}</dd>
                <dt>{t("signature")}</dt>
                <dd className="mono">{plan.signature ?? "—"}</dd>
              </dl>
              {consulted.length > 0 ? (
                <dl className="stack">
                  {consulted.map(([k, v]) => (
                    <Fragment key={k}>
                      <dt>
                        <i className={`sw ${k}`} aria-hidden="true" />
                        {k}
                      </dt>
                      <dd className="chips">
                        {v.map((index) => (
                          <Chip key={index}>{index}</Chip>
                        ))}
                      </dd>
                    </Fragment>
                  ))}
                </dl>
              ) : null}
            </section>
          ) : null}
        </aside>
      )}
    </main>
  );
}
