import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { HistoryRail } from "@/components/HistoryRail";
import { LinkPending } from "@/components/LinkPending";
import { TrustGloss } from "@/components/TrustGloss";
import { Link } from "@/i18n/navigation";
import type { SnapshotOut } from "@/lib/api";
import { getBrain, getHistory, getHistoryPlace } from "@/lib/brains";
import { historyHref, historyOffset } from "@/lib/format";

/** The API verifies every snapshot of a page the first time it is read, so a page is what a reader takes in at once. */
const PAGE_SIZE = 25;
/** How many of them are asked for at a time: the first ones show while the rest are verified. */
const CHUNK = 5;

export async function generateMetadata({ params }: PageProps<"/[locale]/[handle]/[project]/[brain]/history">): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "Brain.tabs" });
  return { title: t("history") };
}

export default async function HistoryPage({ params, searchParams }: PageProps<"/[locale]/[handle]/[project]/[brain]/history">) {
  const { locale, handle, project, brain } = await params;
  const query = await searchParams;
  setRequestLocale(locale);
  const tag = typeof query.tag === "string" ? query.tag : undefined;
  const data = await getBrain(handle, project, brain, tag);
  const given = Array.isArray(query.offset) ? query.offset[0] : query.offset;
  // `at` names a snapshot: the page is the one that holds it, whatever row it is on
  const at = typeof query.at === "string" ? await getHistoryPlace(handle, project, brain, query.at, tag) : null;
  const requested = at === null ? historyOffset(given) : Math.floor(at / PAGE_SIZE) * PAGE_SIZE;
  const offset = requested === "past" ? null : requested;
  const t = await getTranslations("Brain");
  const headDigest = data.head?.snapshot_digest ?? null;
  const historyCount = data.head?.history_count ?? null;
  // each request has one row more than it shows, to tell whether the last one changed the trust root
  const ask = (size: number, from: number) => getHistory(handle, project, brain, size + 1, from, tag);
  // without a count nobody knows how many chunks there are: the page comes whole
  const size = historyCount === null ? PAGE_SIZE : CHUNK;
  const read = offset === null ? [] : await ask(size, offset);
  const rows = read.slice(0, size);
  const pending: Promise<SnapshotOut[] | null>[] = [];
  const end = Math.min(historyCount ?? 0, (offset ?? 0) + PAGE_SIZE);
  // one after the other: the API verifies one snapshot at a time, and the top of the page goes first. A chunk that
  // cannot be read, or that no longer follows the one before because the head moved, is null and so are the next ones:
  // the rows already shown stay, and the page offers to read the rest again
  let last: Promise<SnapshotOut[] | null> = Promise.resolve(read);
  for (let from = (offset ?? 0) + size; rows.length > 0 && from < end; from += size) {
    last = last.then(async (before) => {
      if (!before) return null;
      const chunk = await ask(size, from).catch(() => null);
      return chunk && chunk[0]?.digest === before[size]?.digest ? chunk : null;
    });
    pending.push(last);
  }
  const whole = pending.length
    ? Promise.all(pending).then((chunks) => (chunks.includes(null) ? null : [rows, ...chunks.map((c) => c!.slice(0, size))].flat().map((s) => s.digest)))
    : undefined;
  const base = `/${handle}/${project}/${brain}/history`;
  const count = historyCount ?? (offset === 0 ? rows.length : null);
  const lastOffset = historyCount !== null && historyCount > 0 ? Math.floor((historyCount - 1) / PAGE_SIZE) * PAGE_SIZE : 0;

  return (
    <main id="main" className="forge">
      <div className="content">
        <header className="pagehead">
          <div>
            <h2 className="title">
              {count === null ? `— ${t("snapshots")}` : t("snapshotsN", { n: count })}
            </h2>
            <p className="read">{t("historyLede")}</p>
          </div>
        </header>
        {rows.length === 0 && offset === 0 ? (
          <p className="muted">{t("noHistory")}</p>
        ) : rows.length === 0 ? (
          <>
            <p className="muted">{t("historyEmptyPage")}</p>
            <nav className="formrow" aria-label={t("historyPages")}>
              <Link className="btn" href={historyHref(base, 0, tag)}>
                {t("historyNewer")}
                <LinkPending />
              </Link>
              {lastOffset > 0 ? (
                <Link className="btn ghost" href={historyHref(base, lastOffset, tag)}>
                  {t("historyLast")}
                  <LinkPending />
                </Link>
              ) : null}
            </nav>
          </>
        ) : (
          <HistoryRail
            key={`${offset} ${query.at}`}
            rows={rows}
            after={read[size]}
            pending={pending}
            whole={whole}
            chunkSize={size}
            aimed={at === null ? undefined : String(query.at)}
            headDigest={headDigest}
            historyCount={historyCount}
            offset={offset ?? 0}
            pageSize={PAGE_SIZE}
            base={base} tag={tag}
          />
        )}
      </div>
      <aside className="rail">
        <TrustGloss data={data} />
      </aside>
    </main>
  );
}
