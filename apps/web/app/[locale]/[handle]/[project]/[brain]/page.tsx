import { getFormatter, getTranslations, setRequestLocale } from "next-intl/server";

import { authKind, Chip } from "@/components/Chip";
import { CopyCommand } from "@/components/CopyCommand";
import { Digest } from "@/components/Digest";
import { Icon } from "@/components/Icon";
import { Runhead } from "@/components/Runhead";
import { Stamp } from "@/components/Stamp";
import { TagSelect } from "@/components/TagSelect";
import { TrustGloss } from "@/components/TrustGloss";
import { Link } from "@/i18n/navigation";
import { MODULES, type BrainOut } from "@/lib/api";
import { canWrite, getBrain, getHistory } from "@/lib/brains";

/** Who a signature or key reads as: the empireo handle when a registered key matches, else the subject it claims. */
function signerName(data: BrainOut, fingerprint: string, subject?: string | null): string {
  const key = data.trust_root.find((k) => k.fingerprint === fingerprint);
  return key?.handle ? `@${key.handle}` : (subject ?? key?.subject ?? fingerprint.slice(0, 19) + "…");
}

/** The repository page: the head as an entry, the two verdict stamps, the five modules, and the gloss. */
export default async function BrainPage({ params, searchParams }: PageProps<"/[locale]/[handle]/[project]/[brain]">) {
  const { locale, handle, project, brain } = await params;
  const query = await searchParams;
  setRequestLocale(locale);
  const tag = typeof query.tag === "string" && query.tag ? query.tag : undefined;
  const data = await getBrain(handle, project, brain, tag);
  const t = await getTranslations("Brain");
  const format = await getFormatter();
  const base = `/${handle}/${project}/${brain}`;
  const head = data.head;
  const snapshot = data.snapshot;
  const writer = canWrite(data.role);
  const latest = head ? await getHistory(handle, project, brain, 3) : [];
  const install = data.install ?? null;
  const deep = install?.state === "ready" && install.authenticity?.state ? install.authenticity : null;

  const authState = deep?.state ?? head?.authenticity ?? "unknown";
  const signers = deep
    ? (deep.signatures ?? []).map((s) => {
        const scopes = (s.claimed_scopes ?? []).join(", ");
        const who = signerName(data, s.key, s.subject);
        return scopes ? `${who} (${scopes})` : who;
      })
    : (head?.signers ?? []).map((s) => `${signerName(data, s.fingerprint)}${s.scopes.length ? ` (${s.scopes.join(", ")})` : ""}`);
  const required = deep?.required_scopes ?? [];

  // who made the head, as the snapshot declares it (declared, not vouched: attribution is the authenticity stamp's job)
  const headEntry = latest.find((s) => s.digest === snapshot?.digest);
  const actors = (headEntry?.actors ?? []).map((a) => (typeof a === "string" ? a : a.id));
  const unvouched = (deep?.findings ?? []).some((f) => f.kind === "attribution_unverified");

  /** The authenticity reason, diagnostic rather than descriptive: what the state means for this head, and what the
   * rest of the chain shows (an unsigned head over a signed history reads differently from a never-signed brain). */
  function authenticityWhy(state: string): string {
    const head = data.head!;
    const signedElsewhere = new Set(data.signatures.filter((s) => s.snapshot_digest !== head.snapshot_digest).map((s) => s.snapshot_digest)).size;
    const earlier = signedElsewhere ? ` · ${t("signedEarlier", { n: signedElsewhere })}` : "";
    switch (state) {
      case "authorized":
        return `${t("signedOverHead")}: ${signers.join(", ")}${required.length ? ` · ${t("required")} ${required.join(", ")}` : ""}`;
      case "unsigned":
        return `${t("unsignedWhy")}${earlier}`;
      case "attributable":
        return `${t("attributableWhy")}: ${signers.join(", ")}`;
      case "unauthorized":
        return `${t("unauthorizedWhy")}${required.length ? `: ${required.join(", ")}` : ""}`;
      default:
        return t("indexVerdict");
    }
  }

  const pull = `vitruvio dist pull ${data.pull_reference} --tag ${head?.tag ?? data.brain.default_tag}`;
  const push = `vitruvio dist push ${data.pull_reference} --tag ${data.brain.default_tag}`;
  const created = snapshot?.created_at ? new Date(snapshot.created_at) : null;

  return (
    <main id="main" className="folio">
      <div className="margin">
        <Runhead head="PARADISO · XXX · EMPIREO" plate="rings" />
      </div>
      <div className="text">
        <div className="entry">
          <div className="titleline">
            <h1>{brain}</h1>
            <Chip icon={data.brain.visibility === "public" ? "globe" : "lock"}>{t(data.brain.visibility)}</Chip>
            {data.brain.provider === "external" ? (
              <Chip kind="mono">
                {t("external")} · {data.brain.repository.split("/")[0]}
              </Chip>
            ) : null}
          </div>
          {data.brain.description ? <p className="read">{data.brain.description}</p> : null}
        </div>
        {head && snapshot ? (
          <>
            <section className="entry" aria-labelledby="head-h">
              <div className="line">
                <h2 className="no" id="head-h">
                  {t("head")}
                </h2>
                <TagSelect base={base} current={head.tag} defaultTag={data.brain.default_tag} tags={data.tags.map((h) => ({ tag: h.tag, branch: h.branch }))} />
                {data.tags.length < 2 ? (
                  <span className="no">
                    {head.tag}
                    {head.branch ? ` · ${head.branch}` : ""}
                  </span>
                ) : null}
              </div>
              <div className="line">
                <Digest value={snapshot.digest} n={16} bold />
                <span className="muted">
                  {created ? (
                    <time dateTime={snapshot.created_at!} title={format.dateTime(created, { dateStyle: "medium", timeStyle: "short" })}>
                      {format.relativeTime(created)}
                    </time>
                  ) : (
                    "—"
                  )}
                  {actors.length ? ` · ${t("by")} ${actors.join(", ")}` : ""} · {snapshot.block_count} {t("blocks")} · {t("parentCount", { n: snapshot.parents.length })}
                </span>
              </div>
            </section>
            <section aria-labelledby="verdicts-h">
              <h2 className="sr" id="verdicts-h">
                {t("verdicts")}
              </h2>
              <div className="stamps">
                {install?.state === "ready" ? (
                  <Stamp
                    kind={install.integrity ? "ok" : "bad"}
                    label={t("integrity")}
                    verdict={install.integrity ? t("intact") : t("integrityFailed")}
                    why={install.integrity ? t("intactWhy", { n: install.block_count ?? snapshot.block_count }) : t("integrityFailedWhy")}
                  />
                ) : (
                  <Stamp kind="warn" label={t("integrity")} verdict={t("unverified")} why={t("unverifiedWhy")} />
                )}
                <Stamp kind={authKind(authState) || "warn"} label={t("authenticity")} verdict={authState} why={authenticityWhy(authState)} />
              </div>
              {writer && (authState === "unsigned" || authState === "attributable" || authState === "unauthorized") ? (
                <div className="remedy">
                  <p>{t(`remedy.${authState}`)}</p>
                  {authState === "unsigned" ? <CopyCommand command="vitruvio auth sign <key> && vitruvio dist push" /> : null}
                </div>
              ) : null}
              {unvouched && actors.length ? <p className="note">{t("actorsUnvouched", { actors: actors.join(", ") })}</p> : null}
            </section>
            <div className="scroll">
              <table className="tbl stack">
                <caption className="sr">{t("modulesCaption")}</caption>
                <thead>
                  <tr>
                    <th scope="col">{t("module")}</th>
                    <th scope="col" className="num">
                      {t("blocksHeader")}
                    </th>
                    <th scope="col">{t("root")}</th>
                    <th scope="col">{t("index")}</th>
                  </tr>
                </thead>
                <tbody>
                  {MODULES.map((m) => {
                    const info = head.module_summary[m];
                    return (
                      <tr key={m}>
                        <td className="t">
                          <Link href={`${base}/modules/${m}`}>{m}</Link>
                          <span className="detail">{t(`moduleDesc.${m}`)}</span>
                        </td>
                        <td className="num" data-label={t("blocksHeader")}>
                          {info ? info.block_count : "—"}
                        </td>
                        <td>{info?.root ? <Digest value={info.root} /> : <span className="muted">—</span>}</td>
                        <td className="muted">{info?.embedding_model ? t("vectorIndex", { model: info.embedding_model.split("@")[0] }) : t("none")}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </>
        ) : (
          <div className="empty">
            <h2 className="sc">{t("emptyTitle")}</h2>
            <p className="read">{data.brain.provider === "external" ? t("emptyExternal") : t("emptyBody")}</p>
            {data.brain.provider === "external" ? null : <CopyCommand command={push} />}
          </div>
        )}
      </div>
      <aside className="gloss">
        <TrustGloss data={data} />
        {head ? (
          <section>
            <h2 className="sc">{t("latest")}</h2>
            <div style={{ display: "grid", gap: ".5rem" }}>
              {latest.map((s) => (
                <div className="line" key={s.digest}>
                  <Digest value={s.digest} n={s.digest === snapshot?.digest ? 16 : 12} bold />
                  <span className="muted">{s.created_at ? format.dateTime(new Date(s.created_at), { dateStyle: "medium" }) : "—"}</span>
                  {s.authenticity !== "unknown" ? <Chip kind={authKind(s.authenticity)}>{s.authenticity}</Chip> : null}
                  {s.digest === snapshot?.digest ? <span className="muted">· {t("headMarker")}</span> : null}
                </div>
              ))}
            </div>
            <p style={{ marginTop: ".6rem" }}>
              <Link href={`${base}/history`}>
                {t("allHistory")} · {head.history_count ?? "—"} <Icon name="chev" />
              </Link>
            </p>
          </section>
        ) : null}
        {head ? (
          <section>
            <h2 className="sc">{t("tags")}</h2>
            <ul style={{ margin: 0, paddingLeft: "1.1rem" }}>
              {data.tags.map((tg) => (
                <li key={tg.tag}>
                  {tg.branch ? <Icon name="branch" /> : null}
                  <span className="mono">{tg.tag}</span> <span className="muted">{tg.branch ? `· ${tg.branch}` : `· ${t("release")}`}</span>
                </li>
              ))}
            </ul>
          </section>
        ) : null}
        {head ? (
          <section>
            <h2 className="sc">{t("pull")}</h2>
            <CopyCommand command={pull} />
          </section>
        ) : null}
      </aside>
    </main>
  );
}
