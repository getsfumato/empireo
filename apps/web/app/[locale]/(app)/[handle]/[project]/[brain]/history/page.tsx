import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { HistoryRail } from "@/components/HistoryRail";
import { LinkPending } from "@/components/LinkPending";
import { TrustGloss } from "@/components/TrustGloss";
import { Link } from "@/i18n/navigation";
import { getBrain, getHistory, getHistoryPlace } from "@/lib/brains";
import { historyHref, historyOffset } from "@/lib/format";

/** The API verifies every snapshot of a page the first time it is read, so a page is what a reader takes in at once. */
const PAGE_SIZE = 25;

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
  const read = offset === null ? [] : await getHistory(handle, project, brain, PAGE_SIZE + 1, offset, tag);
  const rows = read.slice(0, PAGE_SIZE);
  const t = await getTranslations("Brain");
  const headDigest = data.head?.snapshot_digest ?? null;
  const historyCount = data.head?.history_count ?? null;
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
            rows={rows}
            after={read[PAGE_SIZE]}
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
