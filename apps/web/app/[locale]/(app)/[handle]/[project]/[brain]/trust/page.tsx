import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { AuthenticityStamp } from "@/components/AuthenticityStamp";
import { Chip } from "@/components/Chip";
import { Digest } from "@/components/Digest";
import { authenticityOf, getBrain } from "@/lib/brains";
import { GLOSSARY_IDS, GlossAnchor } from "@/lib/glossary";

export async function generateMetadata({ params }: PageProps<"/[locale]/[handle]/[project]/[brain]/trust">): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "Brain.tabs" });
  return { title: t("trust") };
}

/** Who may sign this brain and what signed its head: the authenticity seal, the keys the trust root lists, the
 * signatures over the head; beside them the root itself and, once installed, whom the signatures vouch for. */
export default async function TrustPage({ params, searchParams }: PageProps<"/[locale]/[handle]/[project]/[brain]/trust">) {
  const { locale, handle, project, brain } = await params;
  setRequestLocale(locale);
  const query = await searchParams;
  const tag = typeof query.tag === "string" ? query.tag : undefined;
  const data = await getBrain(handle, project, brain, tag);
  const t = await getTranslations("Brain");
  const base = `/${handle}/${project}/${brain}`;
  const head = data.head;
  const overHead = data.signatures.filter((s) => s.snapshot_digest === head?.snapshot_digest);
  const inForce = data.trust_root.filter((k) => k.active).length;
  const required = authenticityOf(data).required;
  // whom the signatures vouch for is the install's own judgement; the registry index cannot say
  const attribution = data.install?.state === "ready" ? (data.install.authenticity?.attribution ?? null) : null;
  const claimed = (
    <span className="muted">
      <GlossAnchor id={GLOSSARY_IDS.claimed} hrefBase={base}>
        <span lang="en">{t("claimed")}</span>
      </GlossAnchor>
    </span>
  );
  return (
    <main id="main" className="forge">
      <div className="content">
        <header className="pagehead">
          <div>
            <h2 className="title">{t("trustRoot")}</h2>
            <p className="read">{t("trustLede")}</p>
          </div>
        </header>
        {head ? (
          <section className="headbar" aria-label={t("verdicts")}>
            <div className="stamps one">
              <AuthenticityStamp data={data} base={base} tag={tag} />
            </div>
          </section>
        ) : null}
        <section className="box" aria-labelledby="keys-h">
          <header>
            <b id="keys-h">{t("trustKeys")}</b>
            {data.trust_root.length ? <span className="muted">{t("trustKeysInForce", { n: inForce })}</span> : null}
          </header>
          {data.trust_root.length === 0 ? (
            <p className="none">{t("noTrustRoot")}</p>
          ) : (
            <div className="scroll">
              <table className="tbl stack">
                <thead>
                  <tr>
                    <th scope="col">{t("fingerprint")}</th>
                    <th scope="col">{t("subject")}</th>
                    <th scope="col" className="c-subject">
                      {t("scopes")}
                    </th>
                    <th scope="col" className="num c-ev">
                      {t("since")}
                    </th>
                    <th scope="col">{t("trustStatus")}</th>
                  </tr>
                </thead>
                <tbody>
                  {data.trust_root.map((k) => (
                    <tr key={k.fingerprint}>
                      <td className="t">
                        <Digest value={k.fingerprint} n={23} bold />
                        <span className="detail mono">{k.public_key.split(" ")[0]}</span>
                        <span className="rowmeta">
                          {k.scopes.map((s) => (
                            <Chip key={s}>{s}</Chip>
                          ))}
                          <span>
                            {t("since")} {k.since}
                          </span>
                        </span>
                      </td>
                      <td>
                        {k.handle ? <span className="handle">@{k.handle}</span> : claimed}
                        <span className="detail">{k.subject ?? ""}</span>
                      </td>
                      <td className="c-subject">
                        <span className="chips">
                          {k.scopes.map((s) => (
                            <Chip key={s}>{s}</Chip>
                          ))}
                        </span>
                      </td>
                      <td className="num c-ev">{k.since}</td>
                      <td>
                        {k.active ? (
                          <Chip icon="check">
                            {t("active")}
                          </Chip>
                        ) : (
                          <Chip>
                            {t("retired")} {k.retired_from}
                          </Chip>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
        <section className="box" aria-labelledby="sigs-h">
          <header>
            <b id="sigs-h">{t("signaturesOverHead")}</b>
            {head ? (
              <span className="muted">
                <Digest value={head.snapshot_digest} />
              </span>
            ) : null}
          </header>
          {overHead.length === 0 ? (
            <p className="none">{t("noSignatures")}</p>
          ) : (
            <div className="scroll">
              <table className="tbl stack">
                <thead>
                  <tr>
                    <th scope="col">{t("trustKey")}</th>
                    <th scope="col">{t("subject")}</th>
                    <th scope="col" className="c-kind">
                      {t("claimedScopes")}
                    </th>
                    <th scope="col" className="c-subject">
                      {t("heldScopes")}
                    </th>
                    <th scope="col">{t("outcome")}</th>
                  </tr>
                </thead>
                <tbody>
                  {overHead.map((s) => {
                    const key = data.trust_root.find((k) => k.fingerprint === s.key_fingerprint);
                    return (
                      <tr key={s.referrer_digest}>
                        <td className="t">
                          <Digest value={s.key_fingerprint} n={23} bold />
                          {s.passkey_confirmed && <p className="detail">{t("passkeyConfirmed")}</p>}
                          <span className="rowmeta">
                            {t("claimedScopes")}
                            {s.scopes.map((x) => (
                              <Chip key={x}>{x}</Chip>
                            ))}
                            <span>
                              {t("heldScopes")}: {key ? key.scopes.join(", ") : "—"}
                            </span>
                          </span>
                        </td>
                        <td>
                          {s.handle ? <span className="handle">@{s.handle}</span> : key ? claimed : <span className="muted">{t("notInTrustRoot")}</span>}
                          <span className="detail">{key?.subject ?? ""}</span>
                        </td>
                        <td className="c-kind">
                          <span className="chips">
                            {s.scopes.map((x) => (
                              <Chip key={x}>{x}</Chip>
                            ))}
                          </span>
                        </td>
                        <td className="c-subject muted">{key ? key.scopes.join(", ") : "—"}</td>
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
        </section>
      </div>
      <aside className="rail">
        <section>
          <h2>{t("trustRoot")}</h2>
          <dl>
            <dt>{t("digest")}</dt>
            <dd>{head?.trust_root_digest ? <Digest value={head.trust_root_digest} /> : "—"}</dd>
            {required.length ? (
              <>
                <dt>{t("trustRequiredScopes")}</dt>
                <dd className="chips">
                  {required.map((s) => (
                    <Chip key={s}>{s}</Chip>
                  ))}
                </dd>
              </>
            ) : null}
            <dt>{t("otherSignatures")}</dt>
            <dd className="mono">{data.signatures.length - overHead.length}</dd>
          </dl>
        </section>
        {attribution ? (
          <section>
            <h2>{t("trustAttribution")}</h2>
            <p className="muted small">{t("trustAttributionLede")}</p>
            <dl>
              <dt>{t("trustVerified")}</dt>
              <dd className="wrap">{attribution.verified?.length ? attribution.verified.join(", ") : "—"}</dd>
              <dt>{t("trustAsserted")}</dt>
              <dd className="wrap">{attribution.asserted?.length ? attribution.asserted.join(", ") : "—"}</dd>
              <dt>{t("trustLegacy")}</dt>
              <dd className="wrap">{attribution.legacy?.length ? attribution.legacy.join(", ") : "—"}</dd>
            </dl>
          </section>
        ) : null}
      </aside>
    </main>
  );
}
