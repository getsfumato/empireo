"use client";

import { useRef, useState } from "react";

export type LandingTab = { key: "brain" | "history" | "block"; label: string };

/** The tabs of the landing's example brain. The tab chosen is written on the page's root as `data-show`, and the
 * stylesheet shows the matching view (the brain as it is read, its history, a block with its evidence). Without a
 * script the first tab and its view stay. */
export function LandingTabs({ label, tabs }: { label: string; tabs: LandingTab[] }) {
  const [current, setCurrent] = useState(tabs[0].key);
  const list = useRef<HTMLDivElement>(null);

  function show(key: LandingTab["key"]) {
    setCurrent(key);
    list.current?.closest<HTMLElement>(".site")?.setAttribute("data-show", key);
  }
  function onKeyDown(event: React.KeyboardEvent) {
    const step = event.key === "ArrowRight" ? 1 : event.key === "ArrowLeft" ? -1 : 0;
    if (!step) return;
    event.preventDefault();
    const index = tabs.findIndex((tab) => tab.key === current);
    const next = tabs[(index + step + tabs.length) % tabs.length];
    show(next.key);
    list.current?.querySelector<HTMLElement>(`[data-key="${next.key}"]`)?.focus();
  }

  return (
    <div className="demotabs" role="tablist" aria-label={label} ref={list} onKeyDown={onKeyDown}>
      {tabs.map((tab) => (
        <button key={tab.key} type="button" role="tab" id={`demo-tab-${tab.key}`} data-key={tab.key} aria-selected={tab.key === current} aria-controls={`demo-view-${tab.key}`} tabIndex={tab.key === current ? 0 : -1} onClick={() => show(tab.key)}>
          {tab.label}
        </button>
      ))}
    </div>
  );
}
