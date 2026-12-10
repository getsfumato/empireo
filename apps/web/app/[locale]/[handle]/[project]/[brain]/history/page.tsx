import { getTranslations, setRequestLocale } from "next-intl/server";

import { HistoryRail } from "@/components/HistoryRail";
import { Runhead } from "@/components/Runhead";
import { TrustGloss } from "@/components/TrustGloss";
import { Link } from "@/i18n/navigation";
import { getBrain, getHistory } from "@/lib/brains";
import { historyHref, historyOffset } from "@/lib/format";

/** The same cap as `HISTORY_LIMIT` on `GET /history`. */
const PAGE_SIZE = 200;

export default async function HistoryPage({ params, searchParams }: PageProps<"/[locale]/[handle]/[project]/[brain]/history">) {
  const { locale, handle, project, brain } = await params;
  const query = await searchParams;
  setRequestLocale(locale);
  const data = await getBrain(handle, project, brain);
  const given = Array.isArray(query.offset) ? query.offset[0] : query.offset;
  const requested = historyOffset(given);
  const offset = requested === "past" ? null : requested;
  const rows = offset === null ? [] : await getHistory(handle, project, brain, PAGE_SIZE, offset);
  const t = await getTranslations("Brain");
  const headDigest = data.head?.snapshot_digest ?? null;
  const historyCount = data.head?.history_count ?? null;
  const base = `/${handle}/${project}/${brain}/history`;
  const count = historyCount ?? (offset === 0 ? rows.length : null);
  const lastOffset = historyCount !== null && historyCount > 0 ? Math.floor((historyCount - 1) / PAGE_SIZE) * PAGE_SIZE : 0;

  return (
    <main id="main" className="folio">
      <div className="margin">
        <Runhead head="PRIMO MOBILE" plate="barque" />
      </div>
      <div className="text">
        <div className="entry">
          <h1>
            {count ?? "—"} {t("snapshots")}
          </h1>
          <p className="read">{t("historyLede")}</p>
        </div>
        {rows.length === 0 && offset === 0 ? (
          <p className="muted">{t("noHistory")}</p>
        ) : rows.length === 0 ? (
          <>
            <p className="muted">{t("historyEmptyPage")}</p>
            <nav className="pager" aria-label={t("historyPages")}>
              <Link className="btn sm" href={historyHref(base, 0)}>
                {t("historyNewer")}
              </Link>
              {lastOffset > 0 ? (
                <Link className="btn sm" href={historyHref(base, lastOffset)}>
                  {t("historyLast")}
                </Link>
              ) : null}
            </nav>
          </>
        ) : (
          <HistoryRail
            rows={rows}
            headDigest={headDigest}
            historyCount={historyCount}
            offset={offset ?? 0}
            pageSize={PAGE_SIZE}
            base={base}
          />
        )}
      </div>
      <aside className="gloss">
        <TrustGloss data={data} />
      </aside>
    </main>
  );
}
