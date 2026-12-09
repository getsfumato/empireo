import { notFound } from "next/navigation";
import { getFormatter, getTranslations, setRequestLocale } from "next-intl/server";

import { CanonicalReading } from "@/components/CanonicalSource";
import { Chip } from "@/components/Chip";
import { CopyCommand } from "@/components/CopyCommand";
import { Icon } from "@/components/Icon";
import { NotInstalledNote } from "@/components/NotInstalledNote";
import { Runhead } from "@/components/Runhead";
import { Link } from "@/i18n/navigation";
import { kb, payloadTitle, short, type BlockOut } from "@/lib/api";
import { getBrain } from "@/lib/brains";
import { getBlock, NotInstalled, readSourceText } from "@/lib/reader";
import { INLINE_TEXT_BYTES, contentMediaType, isBlobDigest, sourceMode, type SourceMode } from "@/lib/source";

/** A block as a text with its apparatus: the payload in the centre, provenance and citations in the gloss. */
export default async function BlockPage({ params }: PageProps<"/[locale]/[handle]/[project]/[brain]/blocks/[id]">) {
  const { locale, handle, project, brain, id: rawId } = await params;
  setRequestLocale(locale);
  const id = decodeURIComponent(rawId); // the segment arrives percent-encoded (sha256%3A…)
  if (!/^sha256:[0-9a-f]{64}$/.test(id)) notFound();
  const data = await getBrain(handle, project, brain);
  const t = await getTranslations("Block");
  const format = await getFormatter();
  const base = `/${handle}/${project}/${brain}`;
  const apiPath = `/b/${handle}/${project}/${brain}`;
  let out: BlockOut | null = null;
  let state: string | null = null;
  try {
    out = await getBlock(apiPath, id);
  } catch (err) {
    if (err instanceof NotInstalled) state = err.state;
    else throw err;
  }
  const block = out?.block;
  const payload = (block?.payload ?? {}) as Record<string, unknown>;
  const title = block ? payloadTitle(payload, short(id, 16) + "…") : short(id, 16) + "…";
  const records = out?.related.records ?? [];
  const cites = Array.from(new Set(records.flatMap((r) => r.record.derived_from ?? [])));
  const isCanonical = block?.memory_type === "canonical";
  const rawBlob = typeof payload.blob === "string" ? payload.blob : null;
  const blob = rawBlob !== null && isBlobDigest(rawBlob) ? rawBlob : null;
  const mediaType = contentMediaType(typeof payload.media_type === "string" ? payload.media_type : "");
  const contentQuery = `media_type=${encodeURIComponent(mediaType)}&name=${encodeURIComponent(title.replace(/[^\w.-]+/g, "_").slice(0, 60))}`;
  const contentHref = blob ? `/api${apiPath}/content/${blob}?${contentQuery}` : null;
  const size = typeof payload.size === "number" ? payload.size : null;
  let mode: SourceMode = sourceMode(mediaType, size);
  let sourceText: string | null = null;
  let bodyOver = false;
  if (blob && mode === "text") {
    try {
      sourceText = await readSourceText(`${apiPath}/content/${blob}?${contentQuery}`, size);
      if (sourceText === null) {
        mode = "file";
        bodyOver = true;
      }
    } catch (err) {
      if (err instanceof NotInstalled) state = err.state;
      else throw err;
    }
  }
  const declaredOver = size !== null && size > INLINE_TEXT_BYTES;
  const fileNote =
    mode !== "file" ? null : declaredOver ? t("tooLarge", { size: kb(size) }) : bodyOver ? t("tooLargeBare") : t("cannotShow");
  const openLabel = mode === "file" ? t("downloadSource") : t("openSource");

  return (
    <main id="main" className="folio">
      <div className="margin">
        <Runhead head="SATURNO" plate="folio" />
        {block ? (
          <div className="marginal">
            <Link href={`${base}/modules/${block.memory_type}`}>
              <Icon name="chev" /> {block.memory_type}
            </Link>
          </div>
        ) : null}
      </div>
      <div className="text">
        {state !== null ? (
          <NotInstalledNote state={state} />
        ) : block ? (
          <>
            <div className="entry">
              <h1>{title}</h1>
              <p className="meta">
                <span>{block.memory_type}</span>
                {typeof payload.kind === "string" ? <Chip>{payload.kind}</Chip> : null}
                <span className="digest" title={id}>
                  {short(id, 16)}…
                </span>
              </p>
            </div>
            <div className="entry">
              <h2 className="sc">{isCanonical ? t("source") : t("statement")}</h2>
              {isCanonical && contentHref ? (
                <CanonicalReading
                  mode={mode}
                  href={contentHref}
                  text={sourceText}
                  alt={title}
                  openLabel={openLabel}
                  fileNote={fileNote}
                  mediaType={mediaType}
                  detail={typeof payload.size === "number" ? ` · ${kb(payload.size)}` : ""}
                  blob={
                    blob ? (
                      <div className="digest" title={blob}>
                        blob {short(blob, 16)}…
                      </div>
                    ) : null
                  }
                />
              ) : isCanonical ? (
                <p className="muted">{mediaType}</p>
              ) : (
                <dl className="payload">
                  {Object.entries(payload)
                    .filter(([k]) => k !== "kind")
                    .map(([k, v]) => (
                      <div key={k} style={{ display: "contents" }}>
                        <dt>{k}</dt>
                        <dd>
                          {typeof v === "string" ? (
                            k === "evidence" || /^sha256:[0-9a-f]{64}$/.test(v) ? (
                              <Link href={`${base}/blocks/${v}`} className="digest">
                                {short(v, 16)}…
                              </Link>
                            ) : (
                              v
                            )
                          ) : Array.isArray(v) && v.every((x) => typeof x === "string") ? (
                            <span>
                              {(v as string[]).map((x, i) => (
                                <span key={i}>
                                  {i > 0 ? ", " : ""}
                                  {/^sha256:[0-9a-f]{64}$/.test(x) ? (
                                    <Link href={`${base}/blocks/${x}`} className="digest">
                                      {short(x)}
                                    </Link>
                                  ) : (
                                    x
                                  )}
                                </span>
                              ))}
                            </span>
                          ) : (
                            <pre>{JSON.stringify(v, null, 1)}</pre>
                          )}
                        </dd>
                      </div>
                    ))}
                </dl>
              )}
            </div>
            {cites.length > 0 ? (
              <div className="entry">
                <h2 className="sc">
                  {t("cites")} · {cites.length}
                </h2>
                {cites.map((c) => (
                  <div className="cite" key={c}>
                    <span className="ico">
                      <Icon name="doc" />
                    </span>
                    <div>
                      <Link href={`${base}/blocks/${c}`}>{short(c, 16)}…</Link>
                    </div>
                  </div>
                ))}
              </div>
            ) : null}
            <details>
              <summary>{t("raw")}</summary>
              <pre className="raw">{JSON.stringify(block, null, 2)}</pre>
            </details>
            <CopyCommand command={id} />
          </>
        ) : null}
      </div>
      <aside className="gloss">
        {out ? (
          <section>
            <h2 className="sc">
              {t("provenance")} · {out.related.count}
            </h2>
            <div className="apparatus">
              {records.map((r) => {
                const rec = r.record;
                const assisted = (rec.assisted_by ?? []).map((a) => a.id).join(", ");
                return (
                  <div className="rec" key={r.block_id}>
                    <span className={`type${rec.record_type === "validation" ? " v" : ""}`}>
                      {rec.record_type} · {t("record")} {short(r.block_id)}
                    </span>
                    {rec.record_type === "derivation" && rec.derived_from?.length ? (
                      <span>
                        {t("derivedFrom")}{" "}
                        {rec.derived_from.map((d) => (
                          <Link key={d} href={`${base}/blocks/${d}`} className="digest" style={{ marginRight: ".3rem" }}>
                            {short(d)}
                          </Link>
                        ))}
                      </span>
                    ) : null}
                    {rec.record_type === "validation" ? (
                      <span>
                        {t("verdict")} <Chip kind={rec.verdict === "validated" ? "ok" : "warn"}>{rec.verdict ?? "—"}</Chip>
                        {rec.checks?.length ? (
                          <>
                            {" "}
                            · {t("checks")} <code>{rec.checks.join(", ")}</code>
                          </>
                        ) : null}
                      </span>
                    ) : null}
                    {rec.actor ? (
                      <span className="muted">
                        {rec.actor.id} ({rec.actor.kind}){assisted ? ` · ${t("assisted")} ${assisted}` : ""}
                      </span>
                    ) : null}
                    <span className="muted">
                      {rec.at ? format.dateTime(new Date(rec.at), { dateStyle: "medium", timeStyle: "short" }) : "—"}
                      {rec.task ? (
                        <>
                          {" "}
                          · {t("task")} <span className="digest">{rec.task.length > 28 ? rec.task.slice(0, 28) + "…" : rec.task}</span>
                        </>
                      ) : null}
                    </span>
                  </div>
                );
              })}
            </div>
          </section>
        ) : null}
        {data.head ? (
          <section>
            <h2 className="sc">{t("membership")}</h2>
            <p className="muted">{t("membershipText")}</p>
            {block && data.head.module_summary[block.memory_type]?.root ? (
              <p className="digest" style={{ marginTop: ".4rem" }}>
                root <b>{short(data.head.module_summary[block.memory_type].root ?? "")}</b>…
              </p>
            ) : null}
          </section>
        ) : null}
      </aside>
    </main>
  );
}
