"use client";

import { useFormatter, useTranslations } from "next-intl";

import { Link } from "@/i18n/navigation";
import type { SnapshotOut } from "@/lib/api";
import { historyHref, short, snapshotAnchor } from "@/lib/format";
import { stateKey } from "@/lib/stamps";

import { authKind, Chip } from "./Chip";
import { Digest } from "./Digest";

/** One page of the chain, newest first. Newer moves towards the head; Older moves towards genesis. */
export function HistoryRail({
  rows,
  headDigest,
  historyCount,
  offset,
  pageSize,
  base,
}: {
  rows: SnapshotOut[];
  headDigest: string | null;
  historyCount: number | null;
  offset: number;
  pageSize: number;
  base: string;
}) {
  const t = useTranslations("Brain");
  const format = useFormatter();
  const loaded = new Set(rows.map((s) => s.digest));
  const hasNewer = offset > 0;
  const olderOffset = offset + rows.length;
  const hasOlder = historyCount !== null && historyCount > olderOffset;
  const from = offset + 1;
  const to = offset + rows.length;
  const newerFrom = Math.max(0, offset - pageSize) + 1;
  const olderTo = historyCount !== null ? Math.min(historyCount, olderOffset + pageSize) : olderOffset + pageSize;

  const pager = () =>
    !hasNewer && !hasOlder ? null : (
      <nav className="pager" aria-label={t("historyPages")}>
        {hasNewer ? (
          <Link className="btn sm" href={historyHref(base, Math.max(0, offset - pageSize))} aria-label={t("historyNewerWhere", { from: newerFrom, to: offset })}>
            {t("historyNewer")}
          </Link>
        ) : null}
        <span>{historyCount !== null ? t("historyRange", { from, to, count: historyCount }) : t("historyWindow", { from, to })}</span>
        {hasOlder ? (
          <Link className="btn sm" href={historyHref(base, olderOffset)} aria-label={t("historyOlderWhere", { from: olderOffset + 1, to: olderTo })}>
            {t("historyOlder")}
          </Link>
        ) : null}
      </nav>
    );

  return (
    <>
      {pager()}
      <div className="rail">
        {rows.map((s, i) => {
          const gov = i + 1 < rows.length && s.trust_root_digest && s.trust_root_digest !== rows[i + 1].trust_root_digest;
          return (
            <div key={s.digest} className="slot">
              <div className={`dot ${s.digest === headDigest ? "head" : gov ? "gov" : ""}`} />
              <div className="row" id={snapshotAnchor(s.digest)}>
                <div className="line">
                  <Digest value={s.digest} bold />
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
                    {s.parents.length === 0
                      ? t("historyGenesis")
                      : s.parents.map((p) =>
                          loaded.has(p) ? (
                            <span className="parent" key={p}>
                              <Digest value={p} href={`#${snapshotAnchor(p)}`} />
                            </span>
                          ) : (
                            <span className="parent" key={p}>
                              <Digest value={p} />
                              <span>({t("parentFurther")})</span>
                            </span>
                          ),
                        )}
                  </span>
                  <span className="muted">
                    {s.block_count} {t("blocks")}
                  </span>
                  {s.actors?.length ? (
                    <span className="muted anywhere">
                      {s.actors.map((a) => (typeof a === "object" && a && "id" in a ? String((a as { id: string }).id) : String(a))).join(", ")}
                    </span>
                  ) : null}
                  {s.integrity === false ? (
                    <Chip kind="bad">
                      <span title="integrity: false">{t("historyIntegrityFailed")}</span>
                    </Chip>
                  ) : null}
                  {s.labels && Object.keys(s.labels).length ? (
                    <span className="muted anywhere">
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
      {pager()}
    </>
  );
}
