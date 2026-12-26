"use client";

import { useFormatter, useTranslations } from "next-intl";
import { useEffect, useRef } from "react";

import { Link } from "@/i18n/navigation";
import type { SnapshotOut } from "@/lib/api";
import { historyHref, short, snapshotAnchor } from "@/lib/format";
import { stateKey } from "@/lib/stamps";

import { authKind, Chip, StateWord } from "./Chip";
import { Digest } from "./Digest";
import { Icon } from "./Icon";
import { LinkPending } from "./LinkPending";

const names = (list: SnapshotOut["actors"]) => (list ?? []).map((a) => (typeof a === "object" && a && "id" in a ? String(a.id) : String(a))).join(", ");

/** One page of the chain, newest first, drawn as a rail. Newer moves towards the head; Older moves towards genesis.
 * Integrity and authenticity are two chips, never one. */
export function HistoryRail({
  rows,
  after,
  aimed,
  headDigest,
  historyCount,
  offset,
  pageSize,
  base,
  tag,
}: {
  rows: SnapshotOut[];
  /** the row that follows this page, only to tell whether the last one changed the trust root */
  after?: SnapshotOut;
  /** the snapshot a link led here for */
  aimed?: string;
  headDigest: string | null;
  historyCount: number | null;
  offset: number;
  pageSize: number;
  base: string;
  tag?: string;
}) {
  const t = useTranslations("Brain");
  const format = useFormatter();
  // the rows arrive after the address was read, so the browser has nothing to scroll to: the row is brought in view
  // here, and takes the focus so that reading goes on from it
  const target = useRef<HTMLLIElement>(null);
  useEffect(() => {
    target.current?.focus({ preventScroll: true });
    target.current?.scrollIntoView({ block: "center" });
  }, [aimed]);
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
      <div className="toolbar">
        <nav className="pager" aria-label={t("historyPages")}>
          <span>{historyCount !== null ? t("historyRange", { from, to, count: historyCount }) : t("historyWindow", { from, to })}</span>
          {hasNewer ? (
            <Link className="btn sm sq" href={historyHref(base, Math.max(0, offset - pageSize), tag)} aria-label={t("historyNewerWhere", { from: newerFrom, to: offset })} title={t("historyNewer")}>
              <Icon name="left" size={14} />
              <LinkPending />
            </Link>
          ) : (
            <button className="btn sm sq" type="button" aria-label={t("historyNewer")} disabled>
              <Icon name="left" size={14} />
            </button>
          )}
          {hasOlder ? (
            <Link className="btn sm sq" href={historyHref(base, olderOffset, tag)} aria-label={t("historyOlderWhere", { from: olderOffset + 1, to: olderTo })} title={t("historyOlder")}>
              <Icon name="right" size={14} />
              <LinkPending />
            </Link>
          ) : (
            <button className="btn sm sq" type="button" aria-label={t("historyOlder")} disabled>
              <Icon name="right" size={14} />
            </button>
          )}
        </nav>
      </div>
    );

  return (
    <>
      {pager()}
      <ul className="hist rise">
        {rows.map((s, i) => {
          const isHead = s.digest === headDigest;
          const before = rows[i + 1] ?? after;
          const gov = before && s.trust_root_digest && s.trust_root_digest !== before.trust_root_digest;
          const who = names(s.actors);
          const assisted = names(s.assisted_by);
          return (
            <li key={s.digest} id={snapshotAnchor(s.digest)} {...(s.digest === aimed ? { ref: target, tabIndex: -1, className: "aimed" } : {})}>
              <i className={isHead ? "dot head" : gov ? "dot gov" : "dot"} aria-hidden="true" />
              <div className="l1">
                <Digest value={s.digest} bold />
                {isHead ? <Chip>{t("headMarker")}</Chip> : null}
                {authKind(s.authenticity) ? (
                  <Chip kind={authKind(s.authenticity)}>
                    <StateWord state={s.authenticity} word={t(`state.${stateKey(s.authenticity)}`)} />
                  </Chip>
                ) : null}
                {s.integrity === true ? (
                  <Chip kind="ok" icon="check">
                    <span title="integrity: true">{t("intact")}</span>
                  </Chip>
                ) : s.integrity === false ? (
                  <Chip kind="bad" icon="x">
                    <span title="integrity: false">{t("historyIntegrityFailed")}</span>
                  </Chip>
                ) : null}
                {s.created_at ? <time dateTime={s.created_at}>{format.dateTime(new Date(s.created_at), { dateStyle: "medium", timeStyle: "short" })}</time> : <time>—</time>}
              </div>
              <div className="l2">
                {who ? <span className="wrap">{who}</span> : null}
                {assisted ? <span className="wrap">{t("historyAssistedBy", { who: assisted })}</span> : null}
                <span>
                  {t("blocksN", { n: s.block_count })}
                </span>
                <span className="parents">
                  {t("parents")}
                  {s.parents.length === 0 ? (
                    <span>{t("historyGenesis")}</span>
                  ) : (
                    s.parents.map((p) =>
                      loaded.has(p) ? (
                        <span className="parent" key={p}>
                          <Digest value={p} n={8} href={`#${snapshotAnchor(p)}`} />
                        </span>
                      ) : (
                        <span className="parent" key={p}>
                          <Digest value={p} n={8} />
                          <span>({t("parentFurther")})</span>
                        </span>
                      ),
                    )
                  )}
                </span>
                {s.labels && Object.keys(s.labels).length ? (
                  <span className="wrap">
                    {Object.entries(s.labels)
                      .map(([k, v]) => `${k}=${v.startsWith("sha256:") ? short(v) + "…" : v}`)
                      .join(" ")}
                  </span>
                ) : null}
              </div>
            </li>
          );
        })}
      </ul>
      {pager()}
    </>
  );
}
