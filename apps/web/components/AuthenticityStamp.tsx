import { getTranslations } from "next-intl/server";
import type { ReactNode } from "react";

import { Link } from "@/i18n/navigation";
import type { BrainOut } from "@/lib/api";
import { authenticityOf } from "@/lib/brains";
import { snapshotAnchor } from "@/lib/format";
import { overviewAuthenticityWhy, stateKey } from "@/lib/stamps";

import { authKind } from "./Chip";
import { Stamp } from "./Stamp";

export { overviewAuthenticityWhy, stateKey };

/** The authenticity seal. The overview (`keys` false) is one diagnostic sentence, with the registry's provisional note
 * when the head is not installed yet. The Trust tab names the signers, the keys the root holds, and an earlier signed
 * snapshot. Both read `authenticityOf`, so the state cannot disagree. */
export async function AuthenticityStamp({ data, base, keys = false }: { data: BrainOut; base: string; keys?: boolean }) {
  const t = await getTranslations("Brain");
  const a = authenticityOf(data);
  let why: ReactNode;
  if (!keys) {
    why = overviewAuthenticityWhy(a, t(`overviewWhy.${stateKey(a.state)}`), t("indexVerdict"));
  } else {
    // the keys the trust root holds, named the way the gloss names them: a handle, or the subject a key only claims
    const held = data.trust_root.filter((k) => k.active).map((k) => (k.handle ? `@${k.handle}` : t("claimedKey", { who: k.subject ?? `${k.fingerprint.slice(0, 19)}…` })));
    const holds = held.length ? ` · ${t("trustHolds", { keys: held.join("; ") })}` : "";
    const earlier = a.lastSigned ? (
      <>
        {" · "}
        <Link href={`${base}/history#${snapshotAnchor(a.lastSigned)}`}>{t("signedEarlier", { n: a.signedElsewhere })}</Link>
      </>
    ) : null;
    switch (a.state) {
      case "authorized":
        why = `${t("signedOverHead")}: ${a.signers.join(", ")}${a.required.length ? ` · ${t("required")} ${a.required.join(", ")}` : ""}`;
        break;
      case "unsigned":
        why = (
          <>
            {t("unsignedWhy")}
            {holds}
            {earlier}
          </>
        );
        break;
      case "attributable":
        why = `${t("attributableWhy")}: ${a.signers.join(", ")}`;
        break;
      case "unauthorized":
        why = `${t("unauthorizedWhy")}${a.required.length ? `: ${a.required.join(", ")}` : ""}${holds}`;
        break;
      default:
        why = t("indexVerdict");
    }
    // an index verdict is provisional until the install judges scopes and quorum; say so after the reason
    if (!a.installed && a.state !== "unknown")
      why = (
        <>
          {why} · {t("indexVerdict")}
        </>
      );
  }
  return <Stamp kind={authKind(a.state)} label={t("authenticity")} verdict={t(`state.${stateKey(a.state)}`)} protocol={a.state} why={why} />;
}
