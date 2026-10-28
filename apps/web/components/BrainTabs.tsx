"use client";

import { useTranslations } from "next-intl";
import { useSelectedLayoutSegment } from "next/navigation";

import { Link } from "@/i18n/navigation";

export function BrainTabs({ base, historyCount, blockCount, openProposals, canWrite }: { base: string; historyCount: number | null; blockCount: number | null; openProposals: number | null; canWrite: boolean }) {
  const t = useTranslations("Brain.tabs");
  // a count of zero is no information: the tab says nothing rather than "0"
  // null on the overview; "blocks" and "search" belong to no tab
  const segment = useSelectedLayoutSegment();
  const items = [
    { segment: null as string | null, href: base, label: t("overview"), count: null as number | null },
    { segment: "modules", href: `${base}/modules/semantic`, label: t("modules"), count: blockCount },
    { segment: "catalog", href: `${base}/catalog`, label: t("catalog"), count: null },
    { segment: "history", href: `${base}/history`, label: t("history"), count: historyCount },
    { segment: "trust", href: `${base}/trust`, label: t("trust"), count: null },
    { segment: "proposals", href: `${base}/proposals`, label: t("proposals"), count: openProposals },
    ...(canWrite ? [{ segment: "settings", href: `${base}/settings`, label: t("settings"), count: null }] : []),
  ];
  return (
    <nav className="tabs" aria-label={t("label")}>
      <div className="in">
        {items.map((item) => (
          <Link key={item.href} href={item.href} aria-current={segment === item.segment ? "page" : undefined}>
            {item.label}
            {item.count ? <span className="count">{item.count}</span> : null}
          </Link>
        ))}
      </div>
    </nav>
  );
}
