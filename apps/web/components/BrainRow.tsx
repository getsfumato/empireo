import { getFormatter, getTranslations } from "next-intl/server";

import { Link } from "@/i18n/navigation";
import { short, type BrainSummary } from "@/lib/api";

import { stateKey } from "./AuthenticityStamp";
import { authKind, Chip } from "./Chip";

/** One brain in a project's list: name, visibility, what the head is, the two verdicts as chips. */
export async function BrainRow({ owner, project, brain }: { owner: string; project: string; brain: BrainSummary }) {
  const t = await getTranslations("Brain");
  const format = await getFormatter();
  const head = brain.head;
  const blocks = head ? Object.values(head.module_summary).reduce((n, m) => n + (m.block_count ?? 0), 0) : 0;
  return (
    <div className="brainrow">
      <div className="name">
        <Link href={`/${owner}/${project}/${brain.slug}`}>{brain.slug}</Link>
        <div className="desc">{brain.description ?? "—"}</div>
      </div>
      <div>
        <Chip icon={brain.visibility === "public" ? "globe" : "lock"}>{t(brain.visibility)}</Chip>
        {brain.provider === "external" ? <Chip kind="mono">{brain.repository.split("/")[0]}</Chip> : null}
      </div>
      <div className="digest">
        {head ? (
          <>
            <b>{short(head.snapshot_digest)}</b>… · {blocks} {t("blocks")} · {format.dateTime(new Date(head.resolved_at), { dateStyle: "medium" })}
          </>
        ) : (
          <span className="muted">{t("notPushed")}</span>
        )}
      </div>
      <div className="verdicts">
        {head ? (
          <>
            <Chip kind="warn">{t("unverified")}</Chip>
            <Chip kind={authKind(head.authenticity)} icon="key">
              <span title={head.authenticity}>{t(`state.${stateKey(head.authenticity)}`)}</span>
            </Chip>
          </>
        ) : (
          <Chip>—</Chip>
        )}
      </div>
    </div>
  );
}
