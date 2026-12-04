import { getTranslations } from "next-intl/server";
import type { ReactNode } from "react";

import { Link } from "@/i18n/navigation";
import type { BrainOut } from "@/lib/api";
import { authenticityOf } from "@/lib/brains";
import { snapshotAnchor } from "@/lib/format";

import { authKind } from "./Chip";
import { Stamp } from "./Stamp";

/** The authenticity seal for the head, with a reason that diagnoses rather than describes: what the state means for this
 * head, and what the rest of the chain shows (an unsigned head over a signed history reads differently from a brain
 * nobody ever signed). The overview and the Trust tab both render this one, so they cannot disagree. */
export async function AuthenticityStamp({ data, base, keys = false }: { data: BrainOut; base: string; keys?: boolean }) {
  const t = await getTranslations("Brain");
  const a = authenticityOf(data);
  // the keys the trust root holds, named the way the gloss names them: a handle, or the subject a key only claims
  const held = data.trust_root.filter((k) => k.active).map((k) => (k.handle ? `@${k.handle}` : t("claimedKey", { who: k.subject ?? `${k.fingerprint.slice(0, 19)}…` })));
  // the overview's gloss already lists the keys; the Trust tab, whose subject they are, names them in the reason
  const holds = keys && held.length ? ` · ${t("trustHolds", { keys: held.join("; ") })}` : "";
  const earlier = a.lastSigned ? (
    <>
      {" · "}
      <Link href={`${base}/history#${snapshotAnchor(a.lastSigned)}`}>{t("signedEarlier", { n: a.signedElsewhere })}</Link>
    </>
  ) : null;
  let why: ReactNode;
  // the overview is one diagnostic sentence. Keys stay in the gloss and on the Trust tab; the remedy sits under the stamps.
  if (!keys) {
    why = t(`overviewWhy.${stateKey(a.state)}`);
    return <Stamp kind={authKind(a.state)} label={t("authenticity")} verdict={t(`state.${stateKey(a.state)}`)} protocol={a.state} why={why} />;
  }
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
  return <Stamp kind={authKind(a.state)} label={t("authenticity")} verdict={t(`state.${stateKey(a.state)}`)} protocol={a.state} why={why} />;
}

const STATES = ["authorized", "unsigned", "attributable", "unauthorized"] as const;
export const stateKey = (state: string) => (STATES as readonly string[]).includes(state) ? (state as (typeof STATES)[number]) : "unknown";
