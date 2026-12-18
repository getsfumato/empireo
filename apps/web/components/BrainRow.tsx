import { getFormatter, getTranslations } from "next-intl/server";

import { Link } from "@/i18n/navigation";
import type { BrainSummary } from "@/lib/api";

import { stateKey } from "./AuthenticityStamp";
import { authKind, Chip } from "./Chip";
import { Digest } from "./Digest";

/** One brain in a project's list: name, visibility, what the head is, the two verdicts as chips. */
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
            <Chip kind="warn">{t("unverified")}</Chip>
            <Chip kind={authKind(head.authenticity)} icon="key">
              <span title={head.authenticity}>{t(`state.${stateKey(head.authenticity)}`)}</span>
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
