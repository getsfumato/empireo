"use client";

import { usePathname } from "next/navigation";
import { useLayoutEffect, useRef } from "react";

/** Put inside a row of links that scrolls sideways on a narrow screen: it brings the current link into the row's view,
 * so the reader sees where they are without scrolling for it. Only the row moves, never the page. */
export function KeepCurrentInView() {
  const mark = useRef<HTMLElement>(null);
  const pathname = usePathname();
  useLayoutEffect(() => {
    const row = mark.current?.parentElement;
    const current = row?.querySelector<HTMLElement>("[aria-current]");
    if (!row || !current) return;
    const [outer, inner] = [row.getBoundingClientRect(), current.getBoundingClientRect()];
    row.scrollLeft += inner.left - outer.left - (outer.width - inner.width) / 2;
  }, [pathname]);
  return <i ref={mark} hidden />;
}
