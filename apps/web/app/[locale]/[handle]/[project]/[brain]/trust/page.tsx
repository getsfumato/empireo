import { getTranslations, setRequestLocale } from "next-intl/server";

import { AuthenticityStamp } from "@/components/AuthenticityStamp";
import { Chip } from "@/components/Chip";
import { Digest } from "@/components/Digest";
import { Runhead } from "@/components/Runhead";
import { getBrain } from "@/lib/brains";
import { GLOSSARY_IDS, GlossAnchor } from "@/lib/glossary";

export default async function TrustPage({ params }: PageProps<"/[locale]/[handle]/[project]/[brain]/trust">) {
  const { locale, handle, project, brain } = await params;
  setRequestLocale(locale);
  const data = await getBrain(handle, project, brain);
  const t = await getTranslations("Brain");
  const head = data.head;
  const overHead = data.signatures.filter((s) => s.snapshot_digest === head?.snapshot_digest);
  return (
    <main id="main" className="folio">
      <div className="margin">
        <Runhead head="GIOVE" plate="key" />
      </div>
      <div className="text">
        <div className="entry">
          <h1>{t("trustRoot")}</h1>
          <p className="read">{t("trustLede")}</p>
        </div>
        {head ? (
          <div className="stamps">
            <AuthenticityStamp data={data} base={`/${handle}/${project}/${brain}`} />
          </div>
        ) : null}
        <div className="entry">
          <h2 className="sc">{t("keysInForce")}</h2>
          {data.trust_root.length === 0 ? (
            <p className="muted">{t("noTrustRoot")}</p>
          ) : (
            <div className="scroll">
              <table className="tbl">
                <thead>
                  <tr>
                    <th>{t("fingerprint")}</th>
                    <th>{t("subject")}</th>
                    <th>{t("scopes")}</th>
                    <th className="num">{t("since")}</th>
                    <th></th>
                  </tr>
                </thead>
                <tbody>
                  {data.trust_root.map((k) => (
                    <tr key={k.fingerprint}>
                      <td>
                        <span className="digest" title={k.fingerprint}>
                          <b>{k.fingerprint.slice(0, 23)}</b>…
                        </span>
                        <span className="detail mono">{k.public_key.split(" ")[0]}</span>
                      </td>
                      <td>
                        {k.handle ? (
                          <span className="handle">{k.handle}</span>
                        ) : (
                          <span className="muted">
                            <GlossAnchor id={GLOSSARY_IDS.claimed} hrefBase={`/${handle}/${project}/${brain}`}>
                              {t("claimed")}
                            </GlossAnchor>
                          </span>
                        )}
                        <span className="detail">{k.subject ?? ""}</span>
                      </td>
                      <td>
                        {k.scopes.map((s) => (
                          <Chip key={s}>{s}</Chip>
                        ))}
                      </td>
                      <td className="num">{k.since}</td>
                      <td>{/* in force or retired is a fact about the key, not a verdict: no verdict colour */}
                        {k.active ? <Chip>{t("active")}</Chip> : <span className="muted">{t("retired")} {k.retired_from}</span>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
        <div className="entry">
          <h2 className="sc">{t("signaturesOverHead")}</h2>
          {overHead.length === 0 ? (
            <p className="muted">{t("noSignatures")}</p>
          ) : (
            <div className="scroll">
              <table className="tbl">
                <thead>
                  <tr>
                    <th>key</th>
                    <th>{t("subject")}</th>
                    <th>{t("claimedScopes")}</th>
                    <th>{t("outcome")}</th>
                  </tr>
                </thead>
                <tbody>
                  {overHead.map((s) => {
                    const key = data.trust_root.find((k) => k.fingerprint === s.key_fingerprint);
                    return (
                      <tr key={s.referrer_digest}>
                        <td>
                          <span className="digest" title={s.key_fingerprint}>
                            <b>{s.key_fingerprint.slice(0, 23)}</b>…
                          </span>
                        </td>
                        <td>
                          {s.handle ? (
                            <span className="handle">{s.handle}</span>
                          ) : (
                            <span className="muted">
                              {key ? (
                                <GlossAnchor id={GLOSSARY_IDS.claimed} hrefBase={`/${handle}/${project}/${brain}`}>
                                  {t("claimed")}
                                </GlossAnchor>
                              ) : (
                                t("notInTrustRoot")
                              )}
                            </span>
                          )}
                          <span className="detail">{key?.subject ?? ""}</span>
                        </td>
                        <td>
                          {s.scopes.map((x) => (
                            <Chip key={x}>{x}</Chip>
                          ))}
                        </td>
                        <td>
                          <Chip kind={s.outcome === "valid" ? "ok" : "bad"} icon={s.outcome === "valid" ? "check" : "x"}>
                            {s.outcome ?? "—"}
                          </Chip>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
      <aside className="gloss">
        <section>
          <h2 className="sc">{t("trustRoot")}</h2>
          <dl>
            <dt>{t("digest")}</dt>
            <dd>{head?.trust_root_digest ? <Digest value={head.trust_root_digest} n={16} /> : "—"}</dd>
            <dt>{t("otherSignatures")}</dt>
            <dd>{data.signatures.length - overHead.length}</dd>
          </dl>
        </section>
      </aside>
    </main>
  );
}
