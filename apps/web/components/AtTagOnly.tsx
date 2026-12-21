"use client";

import { useSearchParams } from "next/navigation";
import type { ReactNode } from "react";

/** Renders its children only while the page reads `tag`. The brain layout cannot see ?tag=, so what it knows about one
 * tag (the install of the default tag, say) hides itself on a page that reads another one instead of speaking for it. */
export function AtTagOnly({ tag, defaultTag, children }: { tag: string; defaultTag: string; children: ReactNode }) {
  const read = useSearchParams().get("tag") || defaultTag;
  return read === tag ? children : null;
}
