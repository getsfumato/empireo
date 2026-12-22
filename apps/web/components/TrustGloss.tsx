import { getTranslations } from "next-intl/server";

import { Link } from "@/i18n/navigation";
import type { BrainOut } from "@/lib/api";
import { canWrite } from "@/lib/brains";
import { GLOSSARY_IDS, GlossAnchor } from "@/lib/glossary";

import { Chip } from "./Chip";
import { Digest } from "./Digest";
import { Icon } from "./Icon";

/** The trust-root summary in the gloss: digest, the keys in force with their handles, their scopes. A key no empireo
 * user has registered reads as "claimed"; to a maintainer the gloss says how it becomes a name, unless the page says it
 * beside its own remedy (`hint={false}`). */
export async function TrustGloss({ data, hint = true, samePage = false }: { data: BrainOut; hint?: boolean; samePage?: boolean }) {
  const writer = canWrite(data.role);
  const t = await getTranslations("Brain");
  const glossary = await getTranslations("Glossary");
  const keys = data.trust_root.filter((k) => k.active);
  const claimed = keys.some((k) => !k.handle);
  const overview = `/${data.owner}/${data.project}/${data.brain.slug}`;
  return (
    <section>
      <h2>{t("trustRoot")}</h2>
      {data.head?.trust_root_digest ? (
        <>
          <dl>
            <dt>{t("digest")}</dt>
            <dd>
              <Digest value={data.head.trust_root_digest} />
            </dd>
            <dt>{t("keysInForce")}</dt>
            <dd>
              {keys.length === 0 ? <span className="muted">—</span> : null}
              {keys.map((k) => (
                <div key={k.fingerprint} className="key">
                  {/* who first, then what empireo knows of them: a handle, or a subject the key only claims */}
                  {k.handle ? (
                    <>
                      <span className="handle">{k.handle}</span> <span className="muted">{k.subject ?? ""}</span>
                    </>
                  ) : (
                    <span className="keywho">
                      <span className="subject">{k.subject ?? ""}</span>{" "}
                      <GlossAnchor id={GLOSSARY_IDS.claimed} hrefBase={overview} samePage={samePage} className="chip">
                        <span lang="en">{t("claimed")}</span>
                      </GlossAnchor>
                    </span>
                  )}
                  <br />
                  <Digest value={k.fingerprint} n={19} />
                </div>
              ))}
            </dd>
            <dt>
              <GlossAnchor id={GLOSSARY_IDS.scope} hrefBase={overview} samePage={samePage}>
                {glossary("scope.term")}
              </GlossAnchor>
            </dt>
            <dd className="chips">
              {Array.from(new Set(keys.flatMap((k) => k.scopes))).map((s) => (
                <Chip key={s}>{s}</Chip>
              ))}
            </dd>
          </dl>
          {claimed && writer && hint ? (
            <p className="note">
              {t.rich("claimedHint", { keys: (chunks) => <Link href="/settings/keys">{chunks}</Link> })}
            </p>
          ) : null}
          <Link className="more" href={`${overview}/trust`}>
            {t("tabs.trust")} <Icon name="right" size={13} />
          </Link>
        </>
      ) : (
        <p className="muted">{t("noTrustRoot")}</p>
      )}
    </section>
  );
}
