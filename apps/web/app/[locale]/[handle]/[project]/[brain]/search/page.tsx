import Image from "next/image";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { BrainSearch } from "@/components/BrainSearch";
import { Chip } from "@/components/Chip";
import { NotInstalledNote } from "@/components/NotInstalledNote";
import { Runhead } from "@/components/Runhead";
import { Link } from "@/i18n/navigation";
import { payloadTitle, short, type SearchOut } from "@/lib/api";
import { getBrain } from "@/lib/brains";
import { NotInstalled, search } from "@/lib/reader";

/** Search answers with evidence: every match carries the canonical sources it rests on and whether it verified. */
export default async function SearchPage({ params, searchParams }: PageProps<"/[locale]/[handle]/[project]/[brain]/search">) {
  const { locale, handle, project, brain } = await params;
  const query = await searchParams;
  setRequestLocale(locale);
  const data = await getBrain(handle, project, brain);
  const t = await getTranslations("Search");
  const base = `/${handle}/${project}/${brain}`;
  const apiPath = `/b/${handle}/${project}/${brain}`;
  const q = typeof query.q === "string" ? query.q.trim() : "";
  let result: SearchOut | null = null;
  let state: string | null = null;
  if (q && data.head) {
    try {
      result = await search(apiPath, q, 20);
    } catch (err) {
      if (err instanceof NotInstalled) state = err.state;
      else throw err;
    }
  }

  return (
    <main id="main" className="folio">
      <div className="margin">
        <Runhead head="PARADISO · IV · LUNA" plate="folio" />
      </div>
      <div className="text">
        <div className="entry">
          <h1>{q ? `“${q}”` : t("title")}</h1>
          <p className="read">{t("lede")}</p>
          <BrainSearch action={`/${locale}${base}/search`} initial={q} />
        </div>
        {state !== null ? (
          <NotInstalledNote state={state} />
        ) : result ? (
          <>
            <div className="line">
              <span className="muted">
                {result.matches.length} {t("results")}
              </span>
              {result.all_verified ? <Chip kind="ok" icon="check">{t("allVerified")}</Chip> : <Chip kind="warn">{t("notAllVerified")}</Chip>}
            </div>
            {result.matches.length === 0 ? (
              <p className="muted">{t("none")}</p>
            ) : (
              <div className="matches">
                {result.matches.map((m) => {
                  const content = (m.content ?? {}) as Record<string, unknown>;
                  const title = payloadTitle(content, short(m.block_id, 16) + "…");
                  const statement = m.span?.excerpt ?? (typeof content.statement === "string" ? content.statement : typeof content.text === "string" ? content.text : "");
                  return (
                    <div className="match" key={m.block_id}>
                      <div className="line">
                        <Link href={`${base}/blocks/${m.block_id}`} className="what">
                          {title}
                        </Link>
                        <Chip>{m.memory_type}</Chip>
                        {typeof content.kind === "string" ? <Chip>{content.kind}</Chip> : null}
                        <span className="muted mono">{m.score ?? ""}</span>
                        {m.verified ? <Chip kind="ok" icon="check">{t("verified")}</Chip> : <Chip kind="warn">{t("unverified")}</Chip>}
                      </div>
                      {statement && statement !== title ? <p className="read">{statement.length > 300 ? statement.slice(0, 300) + "…" : statement}</p> : null}
                      {m.media?.map((media, index) => {
                        const href = `/api${apiPath}/content/${encodeURIComponent(media.blob)}?media_type=${encodeURIComponent(media.media_type)}${media.fragment}`;
                        const label = media.locator ? `${t("openEvidence")} · ${media.locator}` : t("openEvidence");
                        return (
                          <div className="entry" key={`${media.block_id}-${index}`}>
                            <a className="digest" href={href} target="_blank" rel="noopener">{label} ↗</a>
                            {media.media_type.startsWith("audio/") ? (
                              <audio controls preload="none" aria-label={label} src={href} style={{ display: "block", width: "100%", marginTop: 8 }} />
                            ) : /^image\/(jpeg|gif|png)$/.test(media.media_type) ? (
                              <a href={href} target="_blank" rel="noopener" style={{ position: "relative", display: "block", height: 220 }}>
                                <Image src={href} alt={title} fill unoptimized style={{ objectFit: "contain", objectPosition: "left" }} />
                              </a>
                            ) : null}
                          </div>
                        );
                      })}
                      {m.sources?.length ? (
                        <div className="line muted" style={{ fontSize: ".85rem" }}>
                          <span>{t("sources")}:</span>
                          {m.sources.slice(0, 4).map((s) => (
                            <Link key={s.block_id} href={`${base}/blocks/${s.block_id}`} className="digest">
                              {short(s.block_id)}
                            </Link>
                          ))}
                        </div>
                      ) : null}
                    </div>
                  );
                })}
              </div>
            )}
          </>
        ) : null}
      </div>
      <aside className="gloss">
        {result?.verified_against ? (
          <section>
            <h2 className="sc">{t("verifiedAgainst")}</h2>
            <dl>
              {Object.entries(result.verified_against).map(([k, v]) => (
                <div key={k} style={{ display: "contents" }}>
                  <dt>{k}</dt>
                  <dd className="digest">{short(v)}…</dd>
                </div>
              ))}
            </dl>
          </section>
        ) : null}
      </aside>
    </main>
  );
}
