"use client";

import { useTranslations } from "next-intl";
import { useSelectedLayoutSegment, useSearchParams } from "next/navigation";
import { useLayoutEffect, useRef } from "react";

import { Link } from "@/i18n/navigation";

import { Icon } from "./Icon";

/** The tabs of a brain. The red line under the current one is a single element that travels to wherever the current
 * tab is, so changing tab reads as a move and not as two unrelated redraws. */
export function BrainTabs({ base, blockCount, historyCount, openProposals, canWrite }: { base: string; blockCount: number | null; historyCount: number | null; openProposals: number | null; canWrite: boolean }) {
  const t = useTranslations("Brain.tabs");
  // null on the overview; "blocks" belongs to Modules and "search" to no tab
  const tag = useSearchParams().get("tag");
  const raw = useSelectedLayoutSegment();
  const segment = raw === "blocks" ? "modules" : raw;
  const nav = useRef<HTMLDivElement>(null);
  const items = [
    { segment: null as string | null, href: base, icon: "book", label: t("overview"), count: null as number | null },
    { segment: "modules", href: `${base}/modules/semantic`, icon: "layers", label: t("modules"), count: blockCount },
    { segment: "catalog", href: `${base}/catalog`, icon: "grid", label: t("catalog"), count: null },
    { segment: "history", href: `${base}/history`, icon: "history", label: t("history"), count: historyCount },
    { segment: "trust", href: `${base}/trust`, icon: "shield", label: t("trust"), count: null },
    { segment: "proposals", href: `${base}/proposals`, icon: "merge", label: t("proposals"), count: openProposals },
    ...(canWrite ? [{ segment: "settings", href: `${base}/settings`, icon: "sliders", label: t("settings"), count: null }] : []),
  ];

  useLayoutEffect(() => {
    const row = nav.current;
    if (!row) return;
    const place = () => {
      const current = row.querySelector<HTMLElement>("a[aria-current]");
      row.style.setProperty("--x", `${current ? current.offsetLeft : 0}px`);
      row.style.setProperty("--w", `${current ? current.offsetWidth : 0}`);
      current?.scrollIntoView({ block: "nearest", inline: "nearest" });
    };
    place();
    const observer = new ResizeObserver(place);
    observer.observe(row);
    return () => observer.disconnect();
  }, [segment, blockCount, historyCount, openProposals, canWrite]);

  return (
    <nav className="tabs line" aria-label={t("label")}>
      <div className="in" ref={nav}>
        {items.map((item) => (
          <Link key={item.href} href={tag ? item.href + "?tag=" + encodeURIComponent(tag) : item.href} aria-current={segment === item.segment ? "page" : undefined}>
            <Icon name={item.icon} size={15} />
            {item.label}
            {/* a count of zero is no information: the tab says nothing rather than "0" */}
            {item.count ? <span className="count">{item.count}</span> : null}
          </Link>
        ))}
        <i className="ind" aria-hidden="true" />
      </div>
    </nav>
  );
}
