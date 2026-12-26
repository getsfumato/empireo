"use client";

import { usePathname } from "next/navigation";
import { useLayoutEffect, useRef } from "react";

/** Brings a link to the middle of its row, clear of the fade at the edge. Only the row moves, never the page. */
export function centreInRow(row: HTMLElement, link: HTMLElement) {
  const [outer, inner] = [row.getBoundingClientRect(), link.getBoundingClientRect()];
  row.scrollLeft += inner.left - outer.left - (outer.width - inner.width) / 2;
}

/** Put inside a row of links that scrolls sideways on a narrow screen: it brings the current link into the row's view,
 * so the reader sees where they are without scrolling for it. */
export function KeepCurrentInView() {
  const mark = useRef<HTMLElement>(null);
  const pathname = usePathname();
  useLayoutEffect(() => {
    const row = mark.current?.parentElement;
    const current = row?.querySelector<HTMLElement>("[aria-current]");
    if (row && current) centreInRow(row, current);
  }, [pathname]);
  return <i ref={mark} hidden />;
}
