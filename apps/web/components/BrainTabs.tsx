"use client";

import { useTranslations } from "next-intl";

import { Link, usePathname } from "@/i18n/navigation";

export function BrainTabs({ base, historyCount, blockCount, canWrite }: { base: string; historyCount: number | null; blockCount: number | null; canWrite: boolean }) {
  const t = useTranslations("Brain.tabs");
  const pathname = usePathname();
  const items = [
    { href: base, label: t("overview"), count: null as number | null },
    { href: `${base}/modules/semantic`, label: t("modules"), count: blockCount },
    { href: `${base}/catalog`, label: t("catalog"), count: null },
    { href: `${base}/history`, label: t("history"), count: historyCount },
    { href: `${base}/trust`, label: t("trust"), count: null },
    ...(canWrite ? [{ href: `${base}/settings`, label: t("settings"), count: null }] : []),
  ];
  return (
    <nav className="tabs" aria-label="brain">
      <div className="in">
        {items.map((item) => (
          <Link key={item.href} href={item.href} aria-current={pathname === item.href || (item.href !== base && pathname.startsWith(item.href.replace(/\/semantic$/, ""))) ? "page" : undefined}>
            {item.label}
            {item.count !== null ? <span className="count">{item.count}</span> : null}
          </Link>
        ))}
      </div>
    </nav>
  );
}
