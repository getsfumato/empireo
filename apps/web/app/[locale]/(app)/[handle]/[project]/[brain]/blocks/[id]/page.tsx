import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { getFormatter, getTranslations, setRequestLocale } from "next-intl/server";
import { Fragment } from "react";

import { CanonicalReading } from "@/components/CanonicalSource";
import { Chip, verdictKind } from "@/components/Chip";
import { Digest } from "@/components/Digest";
import { Icon } from "@/components/Icon";
import { NotInstalledNote } from "@/components/NotInstalledNote";
import { Link } from "@/i18n/navigation";
import { brainApi } from "@/lib/api-path";
import { kb, payloadTitle, short, sourceName, type BlockOut } from "@/lib/api";
import { getBrain } from "@/lib/brains";
import { getBlock, NotInstalled, readSourceText } from "@/lib/reader";
import { INLINE_TEXT_BYTES, contentMediaType, isBlobDigest, sourceMode, type SourceMode } from "@/lib/source";
import { atTag } from "@/lib/format";

const BLOCK_ID = /^sha256:[0-9a-f]{64}$/;

export async function generateMetadata({ params }: PageProps<"/[locale]/[handle]/[project]/[brain]/blocks/[id]">): Promise<Metadata> {
  const { id, locale } = await params;
  const t = await getTranslations({ locale, namespace: "Block" });
  return { title: t("titled", { id: short(decodeURIComponent(id), 8) }) };
}

/** A block: what it states and what it cites in the content column, its provenance records and its membership in
 * the rail. A canonical block is a source, so its content is the reading of that source. */
export default async function BlockPage({ params, searchParams }: PageProps<"/[locale]/[handle]/[project]/[brain]/blocks/[id]">) {
  const { locale, handle, project, brain, id: rawId } = await params;
  setRequestLocale(locale);
  const id = decodeURIComponent(rawId); // the segment arrives percent-encoded (sha256%3A…)
  if (!BLOCK_ID.test(id)) notFound();
  const query = await searchParams;
  const tag = typeof query.tag === "string" ? query.tag : undefined;
  const data = await getBrain(handle, project, brain, tag);
  const t = await getTranslations("Block");
  const tb = await getTranslations("Brain");
  const format = await getFormatter();
  const base = `/${handle}/${project}/${brain}`;
  const apiPath = brainApi(handle, project, brain);
  let out: BlockOut | null = null;
  let state: string | null = null;
  try {
    out = await getBlock(apiPath, id, tag);
  } catch (err) {
    if (err instanceof NotInstalled) state = err.state;
    else throw err;
  }
  const block = out?.block;
  const payload = (block?.payload ?? {}) as Record<string, unknown>;
  const records = out?.related.records ?? [];
  const cites = Array.from(new Set(records.flatMap((r) => r.record.derived_from ?? [])));
  const isCanonical = block?.memory_type === "canonical";
  const rawBlob = typeof payload.blob === "string" ? payload.blob : null;
  const blob = rawBlob !== null && isBlobDigest(rawBlob) ? rawBlob : null;
  const mediaType = contentMediaType(typeof payload.media_type === "string" ? payload.media_type : "");
  // a canonical payload carries no title: its registration says where it came from, else it is a source of its kind
  const origin = records.find((r) => r.record.block === id && r.record.record_type === "registration" && r.record.origin)?.record.origin ?? null;
  const record = (payload.record ?? null) as { record_type?: unknown } | null;
  const fallback = isCanonical
    ? (sourceName({ block_id: id, origin }) ?? t("sourceOf", { media: mediaType }))
    : typeof record?.record_type === "string"
      ? record.record_type
      : t("titled", { id: short(id, 8) });
  const title = block ? payloadTitle(payload, fallback) : t("titled", { id: short(id, 8) });
  // sources without a name of their own would all download as the same file
  const own = payloadTitle(payload, origin ? title : "");
  const fileName = (own || `${t("source")}_${short(id, 12)}`).replace(/[^\w.-]+/g, "_").slice(0, 60);
  const contentQuery = `tag=${encodeURIComponent(tag ?? "")}&media_type=${encodeURIComponent(mediaType)}&name=${encodeURIComponent(fileName)}`;
  const contentHref = blob ? `/api${apiPath}/content/${blob}?${contentQuery}` : null;
  const size = typeof payload.size === "number" ? payload.size : null;
  let mode: SourceMode = sourceMode(mediaType, size);
  let sourceText: string | null = null;
  let bodyOver = false;
  if (blob && mode === "text") {
    sourceText = await readSourceText(`${apiPath}/content/${blob}?${contentQuery}`, size);
    if (sourceText === null) {
      mode = "file";
      bodyOver = true;
    }
  }
  const declaredOver = size !== null && size > INLINE_TEXT_BYTES;
  const fileNote =
    mode !== "file" ? null : declaredOver ? t("tooLarge", { size: kb(size, locale) }) : bodyOver ? t("tooLargeBare") : t("cannotShow");
  const openLabel = mode === "file" ? t("downloadSource") : t("openSource");

  // the statement is the block's claim and reads large; every other field of the payload is listed under it
  const statement = !isCanonical && typeof payload.statement === "string" ? payload.statement : null;
  const fields = Object.entries(payload).filter(([k]) => k !== "kind" && !(k === "statement" && statement !== null));
  const root = block ? data.head?.module_summary[block.memory_type]?.root ?? null : null;
  const hasRail = out !== null || Boolean(data.head);

  return (
    <main id="main" className={hasRail ? "forge" : "forge norail"}>
      <div className="content">
        {state !== null ? (
          <NotInstalledNote state={state} />
        ) : block ? (
          <>
            <Link className="back" href={atTag(`${base}/modules/${block.memory_type}`, tag)}>
              <Icon name="left" size={14} />
              {block.memory_type}
            </Link>
            <header className="blockhead">
              <h2 className="title">{title}</h2>
              <p className="meta">
                <Chip>
                  <i className={`sw ${block.memory_type}`} aria-hidden="true" />
                  {block.memory_type}
                </Chip>
                {typeof payload.kind === "string" ? <Chip>{payload.kind}</Chip> : null}
                <Digest value={id} n={16} bold />
                {origin && origin !== title ? <span className="origin wrap">{origin}</span> : null}
              </p>
            </header>
            {isCanonical ? (
              <section className="plain">
                <h2>{t("source")}</h2>
                {contentHref ? (
                  <CanonicalReading
                    mode={mode}
                    href={contentHref}
                    text={sourceText}
                    alt={title}
                    openLabel={openLabel}
                    fileNote={fileNote}
                    mediaType={mediaType}
                    detail={typeof payload.size === "number" ? ` · ${kb(payload.size, locale)}` : ""}
                    blob={
                      blob ? (
                        <span>
                          <span className="muted">{t("blob")}</span> <Digest value={blob} n={16} />
                        </span>
                      ) : null
                    }
                  />
                ) : (
                  <p className="muted">{mediaType}</p>
                )}
              </section>
            ) : (
              <section className="plain">
                <h2>{statement !== null ? t("statement") : t("payload")}</h2>
                {statement !== null ? <p className="read big">{statement}</p> : null}
                {fields.length > 0 ? (
                  <dl className="payload">
                    {fields.map(([k, v]) => (
                      <Fragment key={k}>
                        <dt>{k}</dt>
                        {typeof v === "string" ? (
                          <dd>{BLOCK_ID.test(v) ? <Digest value={v} n={16} href={atTag(`${base}/blocks/${v}`, tag)} /> : v}</dd>
                        ) : Array.isArray(v) && v.length > 0 && v.every((x) => typeof x === "string" && BLOCK_ID.test(x)) ? (
                          <dd className="chips">
                            {(v as string[]).map((x) => (
                              <Digest key={x} value={x} n={12} href={atTag(`${base}/blocks/${x}`, tag)} />
                            ))}
                          </dd>
                        ) : Array.isArray(v) && v.every((x) => typeof x === "string") ? (
                          <dd>{(v as string[]).join(", ")}</dd>
                        ) : (
                          <dd>
                            <pre>{JSON.stringify(v, null, 1)}</pre>
                          </dd>
                        )}
                      </Fragment>
                    ))}
                  </dl>
                ) : null}
              </section>
            )}
            {cites.length > 0 ? (
              <section className="plain">
                <h2>
                  {t("cites")} · {cites.length}
                </h2>
                {cites.map((c) => (
                  <Link className="cite" href={atTag(`${base}/blocks/${c}`, tag)} key={c}>
                    <Icon name="doc" size={20} />
                    <span>
                      <span className="digest" title={c}>
                        <b>{short(c, 16)}</b>…
                      </span>
                    </span>
                    <Icon name="right" size={15} />
                  </Link>
                ))}
              </section>
            ) : null}
            <details className="rawblock">
              <summary>
                <Icon name="right" size={14} />
                {t("raw")}
              </summary>
              <pre>{JSON.stringify(block, null, 2)}</pre>
            </details>
          </>
        ) : null}
      </div>
      {hasRail ? (
        <aside className="rail">
          {out ? (
            <section>
              <h2>
                {t("provenance")} · {out.related.count}
              </h2>
              <ul className="records rise">
                {records.map((r) => {
                  const rec = r.record;
                  const assisted = (rec.assisted_by ?? []).map((a) => a.id).join(", ");
                  return (
                    <li key={r.block_id}>
                      <i className="dot" aria-hidden="true" />
                      <span className="rtype">{rec.record_type}</span>
                      <span>
                        <Digest value={r.block_id} n={8} href={atTag(`${base}/blocks/${r.block_id}`, tag)} />
                      </span>
                      {rec.record_type === "derivation" && rec.derived_from?.length ? (
                        <span>
                          {t("derivedFrom")}{" "}
                          {rec.derived_from.map((d) => (
                            <Digest key={d} value={d} n={8} href={atTag(`${base}/blocks/${d}`, tag)} />
                          ))}
                        </span>
                      ) : null}
                      {rec.record_type === "validation" ? (
                        <span>
                          <Chip kind={verdictKind(rec.verdict)} icon={rec.verdict === "validated" ? "check" : undefined}>
                            {rec.verdict ? <span lang="en">{rec.verdict}</span> : "—"}
                          </Chip>
                          {rec.checks?.length ? (
                            <>
                              {" "}
                              <code className="wrap">{rec.checks.join(", ")}</code>
                            </>
                          ) : null}
                        </span>
                      ) : null}
                      {rec.actor ? (
                        <span className="muted wrap">
                          {rec.actor.id}
                          {assisted ? ` · ${t("assisted")} ${assisted}` : ""}
                        </span>
                      ) : null}
                      <span className="muted">
                        {rec.at ? <time dateTime={rec.at}>{format.dateTime(new Date(rec.at), { dateStyle: "medium", timeStyle: "short" })}</time> : "—"}
                        {rec.task ? (
                          <>
                            {" "}
                            · {t("task")} <span className="mono">{rec.task.length > 28 ? rec.task.slice(0, 28) + "…" : rec.task}</span>
                          </>
                        ) : null}
                      </span>
                    </li>
                  );
                })}
              </ul>
            </section>
          ) : null}
          {data.head ? (
            <section>
              <h2>{t("membership")}</h2>
              <p className="muted small">{t("membershipText")}</p>
              {root ? (
                <p>
                  <span className="muted">{tb("root")}</span> <Digest value={root} n={12} bold />
                </p>
              ) : null}
            </section>
          ) : null}
        </aside>
      ) : null}
    </main>
  );
}
