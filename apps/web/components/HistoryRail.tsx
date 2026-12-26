"use client";

import { useFormatter, useTranslations } from "next-intl";
import { Suspense, use, useEffect, useRef, useTransition, type RefObject } from "react";

import { Link, useRouter } from "@/i18n/navigation";
import type { SnapshotOut } from "@/lib/api";
import { historyHref, short, snapshotAnchor } from "@/lib/format";
import { stateKey } from "@/lib/stamps";

import { Orbit } from "./brand/Orbit";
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
  pending = [],
  whole,
  chunkSize = 1,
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
  /** the rest of the page, `chunkSize` rows at a time and one more to compare the last with: verifying a snapshot for the
   * first time is slow, so the page does not wait for all of them */
  pending?: Promise<SnapshotOut[] | null>[];
  /** the digests of the page once every row is here */
  whole?: Promise<string[] | null>;
  chunkSize?: number;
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
  const hasNewer = offset > 0;
  // the pager stands while the rows arrive, so it counts by the history and not by what is here
  const olderOffset = pending.length > 0 && historyCount !== null ? Math.min(historyCount, offset + pageSize) : offset + rows.length;
  const hasOlder = historyCount !== null && historyCount > olderOffset;
  const from = offset + 1;
  const to = olderOffset;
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

  // what the reader does here counts, not a scroll left over from the page they came from
  const acted = useRef(false);
  useEffect(() => {
    const act = () => {
      acted.current = true;
    };
    const signs = ["wheel", "touchmove", "pointerdown", "keydown"] as const;
    for (const sign of signs) window.addEventListener(sign, act, { passive: true });
    return () => {
      for (const sign of signs) window.removeEventListener(sign, act);
    };
  }, []);
  const shared = { aimed, headDigest, whole, acted };

  return (
    <>
      {pager()}
      <ul className="hist rise">
        <Rows rows={rows} after={after} {...shared} />
        {pending.map((chunk, i) => (
          <Suspense key={i} fallback={<Waiting rows={Math.min(chunkSize, Math.max(1, to - offset - rows.length - i * chunkSize))} />}>
            <Arriving chunk={chunk} size={chunkSize} {...shared} />
          </Suspense>
        ))}
      </ul>
      {whole ? (
        <div role="status">
          <Suspense
            fallback={
              <p className="installing">
                <Orbit size={26} label="" />
                <span>{t("historyVerifying")}</span>
              </p>
            }
          >
            <Settled whole={whole} />
          </Suspense>
        </div>
      ) : null}
      {pager()}
    </>
  );
}

type Shared = { aimed?: string; headDigest: string | null; whole?: Promise<string[] | null>; acted: RefObject<boolean> };

function Rows({ rows, after, aimed, headDigest, whole, acted }: { rows: SnapshotOut[]; after?: SnapshotOut } & Shared) {
  const t = useTranslations("Brain");
  const format = useFormatter();
  // the rows arrive after the address was read, so the browser has nothing to scroll to: the row is brought in view
  // here, and takes the focus so that reading goes on from it, unless the reader has already gone elsewhere
  const target = useRef<HTMLLIElement>(null);
  useEffect(() => {
    if (acted.current) return;
    target.current?.focus({ preventScroll: true });
    target.current?.scrollIntoView({ block: "center" });
  }, [aimed, acted]);
  const loaded = new Set(rows.map((s) => s.digest));
  return rows.map((s, i) => {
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
                loaded.has(p) || !whole ? (
                  <Parent key={p} digest={p} here={loaded.has(p)} />
                ) : (
                  <Suspense key={p} fallback={<Digest value={p} n={8} />}>
                    <ParentLater digest={p} whole={whole} />
                  </Suspense>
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
  });
}

function Arriving({ chunk, size, ...shared }: { chunk: Promise<SnapshotOut[] | null>; size: number } & Shared) {
  const read = use(chunk);
  if (!read) return null;
  return <Rows rows={read.slice(0, size)} after={read[size]} {...shared} />;
}

/** Rows still being verified: their place and nothing about them. */
function Waiting({ rows }: { rows: number }) {
  return Array.from({ length: rows }, (_, i) => (
    <li key={i} className="skrows" aria-hidden="true">
      <i className="dot" />
      <span className="sk w30" />
      <span className="sk w60" />
    </li>
  ));
}

/** Every row is here, or the rest could not be read and can be asked for again. */
function Settled({ whole }: { whole: Promise<string[] | null> }) {
  const t = useTranslations("Brain");
  const router = useRouter();
  const [busy, start] = useTransition();
  const all = use(whole);
  if (all) return <span className="sr">{t("historyWhole", { n: all.length })}</span>;
  return (
    <div className="formrow">
      <p className="notice">{t("historyRestFailed")}</p>
      <button className="btn" type="button" aria-busy={busy || undefined} onClick={() => !busy && start(() => router.refresh())}>
        {t("historyRestRetry")}
      </button>
    </div>
  );
}

function Parent({ digest, here }: { digest: string; here: boolean }) {
  const t = useTranslations("Brain");
  return (
    <span className="parent">
      <Digest value={digest} n={8} href={here ? `#${snapshotAnchor(digest)}` : undefined} />
      {here ? null : <span>({t("parentFurther")})</span>}
    </span>
  );
}

/** Whether the parent is on this page is known when the whole page is. */
function ParentLater({ digest, whole }: { digest: string; whole: Promise<string[] | null> }) {
  const all = use(whole);
  return all ? <Parent digest={digest} here={all.includes(digest)} /> : <Digest value={digest} n={8} />;
}
