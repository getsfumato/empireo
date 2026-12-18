"use client";

import { useSelectedLayoutSegment } from "next/navigation";
import type { ReactNode } from "react";

/** The frame of the brain header. Away from the overview it is compact: on a phone the description and the actions
 * step aside so the page under the tabs starts sooner. */
export function BrainHeadFrame({ children }: { children: ReactNode }) {
  const segment = useSelectedLayoutSegment();
  return <div className={segment === null ? "brainhead" : "brainhead compact"}>{children}</div>;
}
