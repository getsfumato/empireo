import { getFormatter, getTranslations, setRequestLocale } from "next-intl/server";

import { authKind, Chip } from "@/components/Chip";
import { CopyCommand } from "@/components/CopyCommand";
import { Icon } from "@/components/Icon";
import { Runhead } from "@/components/Runhead";
import { Stamp } from "@/components/Stamp";
import { TrustGloss } from "@/components/TrustGloss";
import { Link } from "@/i18n/navigation";
import { MODULES, short } from "@/lib/api";
import { getBrain, getHistory } from "@/lib/brains";

/** The repository page: the head as an entry, the two verdict stamps, the five modules, and the gloss. */
export default async function BrainPage({ params }: PageProps<"/[locale]/[handle]/[project]/[brain]">) {
  const { locale, handle, project, brain } = await params;
  setRequestLocale(locale);
  const data = await getBrain(handle, project, brain);
  const t = await getTranslations("Brain");
  const format = await getFormatter();
  const base = `/${handle}/${project}/${brain}`;
  const head = data.head;
  const snapshot = data.snapshot;
  const latest = head ? await getHistory(handle, project, brain, 3) : [];
  const signers = head?.signers ?? [];
  const named = signers.map((s) => {
    const key = data.trust_root.find((k) => k.fingerprint === s.fingerprint);
    return key?.handle ? `@${key.handle}` : (key?.subject ?? s.fingerprint.slice(0, 19) + "…");
  });
  const install = data.install ?? null;
  const deepSigners = (install?.authenticity?.signatures ?? []).map((s) => {
    const key = data.trust_root.find((k) => k.fingerprint === s.key);
    const who = key?.handle ? `@${key.handle}` : (s.subject ?? key?.subject ?? s.key.slice(0, 19) + "…");
    const scopes = (s.claimed_scopes ?? []).join(", ");
    return scopes ? `${who} (${scopes})` : who;
  });
  const pull = `vitruvio dist pull ${data.pull_reference} --tag ${head?.tag ?? data.brain.default_tag}`;
  const push = `vitruvio dist push ${data.pull_reference} --tag ${data.brain.default_tag}`;

  return (
    <main className="folio">
      <div className="margin">
        <Runhead head="PARADISO · XXX · EMPIREO" />
      </div>
      <div className="text">
        <div className="entry">
          <div className="titleline">
            <h1>
              <Link href={`/${handle}/${project}`} className="muted" style={{ fontWeight: 400 }}>
                {project}
              </Link>{" "}
              <span className="muted">/</span> {brain}
            </h1>
            <Chip icon={data.brain.visibility === "public" ? "globe" : "lock"}>{t(data.brain.visibility)}</Chip>
            {data.brain.provider === "external" ? <Chip kind="mono">{t("external")} · {data.brain.repository.split("/")[0]}</Chip> : null}
          </div>
          {data.brain.description ? <p className="read">{data.brain.description}</p> : null}
        </div>
        {head && snapshot ? (
          <>
            <div className="entry">
              <span className="no">
                {t("head")} · {head.tag}
                {head.branch ? ` · ${head.branch}` : ""}
              </span>
              <div className="line">
                <span className="digest" title={snapshot.digest}>
                  <b>{short(snapshot.digest, 16)}</b>…
                </span>
                <span className="muted">
                  {snapshot.created_at ? format.dateTime(new Date(snapshot.created_at), { dateStyle: "medium", timeStyle: "short" }) : "—"} · {snapshot.block_count}{" "}
                  {t("blocks")} · {snapshot.parents.length} {snapshot.parents.length === 1 ? t("parent") : t("parents")}
                </span>
              </div>
            </div>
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
              {install?.state === "ready" && install.authenticity?.state ? (
                <Stamp
                  kind={authKind(install.authenticity.state) || "warn"}
                  label={t("authenticity")}
                  verdict={install.authenticity.state}
                  why={
                    deepSigners.length
                      ? `${t("signedOverHead")}: ${deepSigners.join(", ")}${install.authenticity.required_scopes?.length ? ` · ${t("required")} ${install.authenticity.required_scopes.join(", ")}` : ""}`
                      : t("noSignatures")
                  }
                />
              ) : (
                <Stamp
                  kind={authKind(head.authenticity) || "warn"}
                  label={t("authenticity")}
                  verdict={head.authenticity}
                  why={signers.length ? `${t("signedOverHead")}: ${named.join(", ")} (${Array.from(new Set(signers.flatMap((s) => s.scopes))).join(", ")})` : t("noSignatures")}
                />
              )}
            </div>
            <div className="scroll">
              <table className="tbl stack">
                <thead>
                  <tr>
                    <th>{t("module")}</th>
                    <th className="num">{t("blocks")}</th>
                    <th>{t("root")}</th>
                    <th>{t("index")}</th>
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
                        <td className="num" data-label={t("blocks")}>
                          {info ? info.block_count : "—"}
                        </td>
                        <td>{info?.root ? <span className="digest" title={info.root}>{short(info.root)}…</span> : <span className="muted">—</span>}</td>
                        <td className="muted">{info?.embedding_model ? `vector · ${info.embedding_model.split("@")[0]}` : t("none")}</td>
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
        <TrustGloss data={data} base={base} />
        {head ? (
          <section>
            <h2 className="sc">{t("latest")}</h2>
            <div style={{ display: "grid", gap: ".5rem" }}>
              {latest.map((s) => (
                <div className="line" key={s.digest}>
                  <span className="digest" title={s.digest}>
                    <b>{short(s.digest)}</b>
                  </span>
                  <span className="muted">{s.created_at ? format.dateTime(new Date(s.created_at), { dateStyle: "medium" }) : "—"}</span>
                  {s.authenticity !== "unknown" ? <Chip kind={authKind(s.authenticity)}>{s.authenticity}</Chip> : null}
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
        <section>
          <h2 className="sc">{t("tags")}</h2>
          {data.tags.length === 0 ? (
            <p className="muted">—</p>
          ) : (
            <ul style={{ margin: 0, paddingLeft: "1.1rem" }}>
              {data.tags.map((tg) => (
                <li key={tg.tag}>
                  {tg.branch ? <Icon name="branch" /> : null}
                  <span className="mono">{tg.tag}</span> <span className="muted">{tg.branch ? `· ${tg.branch}` : `· ${t("release")}`}</span>
                </li>
              ))}
            </ul>
          )}
        </section>
        <section>
          <h2 className="sc">{t("pull")}</h2>
          <CopyCommand command={pull} />
        </section>
      </aside>
    </main>
  );
}
