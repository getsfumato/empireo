import { getFormatter, getTranslations } from "next-intl/server";

import { Link } from "@/i18n/navigation";
import type { BrainSummary } from "@/lib/api";

import { stateKey } from "./AuthenticityStamp";
import { authKind, Chip, StateWord } from "./Chip";
import { Digest } from "./Digest";

/** One brain in a project's list: name, visibility, what the head is, the two verdicts as chips, each named for a
 * screen reader. */
export async function BrainRow({ owner, project, brain }: { owner: string; project: string; brain: BrainSummary }) {
  const t = await getTranslations("Brain");
  const tp = await getTranslations("Projects");
  const format = await getFormatter();
  const head = brain.head;
  const blocks = head ? Object.values(head.module_summary).reduce((n, m) => n + (m.block_count ?? 0), 0) : 0;
  return (
    <li>
      <span className="name">
        <Link href={`/${owner}/${project}/${brain.slug}`}>{brain.slug}</Link>
        <Chip icon={brain.visibility === "public" ? "globe" : "lock"}>{t(brain.visibility)}</Chip>
        {brain.provider === "external" ? <Chip kind="mono">{brain.repository.split("/")[0]}</Chip> : null}
        <span className="detail">{brain.description ?? tp("noDescription")}</span>
      </span>
      {head ? (
        <>
          <span className="headcol">
            <Digest value={head.snapshot_digest} n={12} bold />
            <span className="muted">
              {t("blocksN", { n: blocks })} · {format.dateTime(new Date(head.resolved_at), { dateStyle: "medium" })}
            </span>
          </span>
          <span className="verdicts">
            {/* the list does not carry the install, so integrity reads as on a brain not yet installed: neutral, unverified */}
            <Chip>
              <span className="sr-only">{t("integrity")}: </span>
              {t("unverified")}
            </Chip>
            <Chip kind={authKind(head.authenticity)} icon="key">
              <span className="sr-only">{t("authenticity")}: </span>
              <StateWord state={head.authenticity} word={t(`state.${stateKey(head.authenticity)}`)} />
            </Chip>
          </span>
        </>
      ) : (
        <>
          <span className="headcol muted">{t("notPushed")}</span>
          <span className="verdicts" />
        </>
      )}
    </li>
  );
}
