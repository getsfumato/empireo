"use client";

import { useFormatter, useTranslations } from "next-intl";
import { useSelectedLayoutSegment, useSearchParams } from "next/navigation";
import { useLayoutEffect, useRef } from "react";

import { Link } from "@/i18n/navigation";
import { atTag } from "@/lib/format";

import { Icon } from "./Icon";
import { centreInRow } from "./KeepCurrentInView";
import { LinkPending } from "./LinkPending";

/** What the tabs count for one tag: its blocks and the length of its history. */
export type TabCounts = { blocks: number | null; history: number | null };

/** The tabs of a brain. The red line under the current one is a single element that travels to wherever the current
 * tab is, so changing tab reads as a move and not as two unrelated redraws. The counts are those of the tag being read:
 * the layout cannot see ?tag=, so it hands over every tag's counts and the tabs pick theirs. */
export function BrainTabs({ base, counts, defaultTag, openProposals, canWrite }: { base: string; counts: Record<string, TabCounts>; defaultTag: string; openProposals: number | null; canWrite: boolean }) {
  const t = useTranslations("Brain.tabs");
  const format = useFormatter();
  const tag = useSearchParams().get("tag");
  const { blocks: blockCount, history: historyCount } = counts[tag || defaultTag] ?? { blocks: null, history: null };
  // null on the overview; "blocks" belongs to Modules and "search" to no tab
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
      if (current) centreInRow(row, current);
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
          <Link key={item.href} href={atTag(item.href, tag ?? undefined)} aria-current={segment === item.segment ? "page" : undefined}>
            <Icon name={item.icon} size={15} />
            {item.label}
            {/* a count of zero is no information: the tab says nothing rather than "0" */}
            {item.count ? <span className="count">{format.number(item.count)}</span> : null}
            <LinkPending />
          </Link>
        ))}
        <i className="ind" aria-hidden="true" />
      </div>
    </nav>
  );
}
