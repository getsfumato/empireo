import { getTranslations } from "next-intl/server";

import { Link } from "@/i18n/navigation";
import { short, type BrainOut } from "@/lib/api";

import { Chip } from "./Chip";
import { Icon } from "./Icon";

/** The trust-root summary in the gloss: digest, the keys in force with their handles, their scopes. */
export async function TrustGloss({ data, base }: { data: BrainOut; base: string }) {
  const t = await getTranslations("Brain");
  const keys = data.trust_root.filter((k) => k.active);
  return (
    <section>
      <h2 className="sc">{t("trustRoot")}</h2>
      {data.head?.trust_root_digest ? (
        <dl>
          <dt>digest</dt>
          <dd className="digest" title={data.head.trust_root_digest}>
            {short(data.head.trust_root_digest)}…
          </dd>
          <dt>{t("signedBy")}</dt>
          <dd>
            {keys.length === 0 ? <span className="muted">—</span> : null}
            {keys.map((k) => (
              <div key={k.fingerprint} style={{ marginBottom: ".3rem" }}>
                {k.handle ? <span className="handle">{k.handle}</span> : <span className="muted">{t("claimed")}</span>}{" "}
                <span className="muted">{k.subject ?? ""}</span>
                <br />
                <span className="digest" title={k.fingerprint}>
                  {k.fingerprint.slice(0, 19)}…
                </span>
              </div>
            ))}
          </dd>
          <dt>{t("scopes")}</dt>
          <dd>
            {Array.from(new Set(keys.flatMap((k) => k.scopes))).map((s) => (
              <Chip key={s}>{s}</Chip>
            ))}
          </dd>
        </dl>
      ) : (
        <p className="muted">{t("noTrustRoot")}</p>
      )}
      <p style={{ marginTop: ".6rem" }}>
        <Link href={`${base}/trust`}>
          {t("tabs.trust")} <Icon name="chev" />
        </Link>
      </p>
    </section>
  );
}
