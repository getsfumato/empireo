import { getFormatter, getTranslations, setRequestLocale } from "next-intl/server";

import { stateKey } from "@/components/AuthenticityStamp";
import { authKind, Chip } from "@/components/Chip";
import { Runhead } from "@/components/Runhead";
import { TrustGloss } from "@/components/TrustGloss";
import { short } from "@/lib/api";
import { snapshotAnchor } from "@/lib/format";
import { getBrain, getHistory } from "@/lib/brains";

export default async function HistoryPage({ params }: PageProps<"/[locale]/[handle]/[project]/[brain]/history">) {
  const { locale, handle, project, brain } = await params;
  setRequestLocale(locale);
  const data = await getBrain(handle, project, brain);
  const rows = await getHistory(handle, project, brain, 200);
  const t = await getTranslations("Brain");
  const format = await getFormatter();
  const headDigest = data.head?.snapshot_digest;
  return (
    <main id="main" className="folio">
      <div className="margin">
        <Runhead head="PARADISO · XXVII · PRIMO MOBILE" plate="barque" />
      </div>
      <div className="text">
        <div className="entry">
          <h1>
            {rows.length} {t("snapshots")}
          </h1>
          <p className="read">{t("historyLede")}</p>
        </div>
        {rows.length === 0 ? (
          <p className="muted">{t("noHistory")}</p>
        ) : (
          <div className="rail">
            {rows.map((s, i) => {
              const gov = i + 1 < rows.length && s.trust_root_digest && s.trust_root_digest !== rows[i + 1].trust_root_digest;
              return (
                <div key={s.digest} style={{ display: "contents" }}>
                  <div className={`dot ${s.digest === headDigest ? "head" : gov ? "gov" : ""}`} />
                  <div className="row" id={snapshotAnchor(s.digest)}>
                    <div className="line">
                      <span className="digest" title={s.digest}>
                        <b>{short(s.digest)}</b>
                      </span>
                      <span className="muted">{s.created_at ? format.dateTime(new Date(s.created_at), { dateStyle: "medium", timeStyle: "short" }) : "—"}</span>
                      {authKind(s.authenticity) ? (
                        <Chip kind={authKind(s.authenticity)}>
                          <span title={s.authenticity}>{t(`state.${stateKey(s.authenticity)}`)}</span>
                        </Chip>
                      ) : null}
                      {s.digest === headDigest ? <Chip>{t("headMarker")}</Chip> : null}
                    </div>
                    <div className="line">
                      <span className="muted">
                        {t("parents")}:{" "}
                        {s.parents.length === 0 ? t("historyGenesis") : s.parents.map((p) => (
                          <span className="digest" title={p} key={p} style={{ marginRight: ".4rem" }}>
                            {short(p)}
                          </span>
                        ))}
                      </span>
                      <span className="muted">
                        {s.block_count} {t("blocks")}
                      </span>
                      {s.actors?.length ? (
                        <span className="muted" style={{ overflowWrap: "anywhere" }}>
                          {s.actors.map((a) => (typeof a === "object" && a && "id" in a ? String((a as { id: string }).id) : String(a))).join(", ")}
                        </span>
                      ) : null}
                      {s.integrity === false ? (
                        <Chip kind="bad">
                          <span title="integrity: false">{t("historyIntegrityFailed")}</span>
                        </Chip>
                      ) : null}
                      {s.labels && Object.keys(s.labels).length ? (
                        <span className="muted" style={{ overflowWrap: "anywhere" }}>
                          {Object.entries(s.labels)
                            .map(([k, v]) => `${k}=${v.startsWith("sha256:") ? short(v) + "…" : v}`)
                            .join(" ")}
                        </span>
                      ) : null}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
      <aside className="gloss">
        <TrustGloss data={data} />
      </aside>
    </main>
  );
}
