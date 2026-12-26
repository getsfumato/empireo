"use client";

import { useLinkStatus } from "next/link";

/** Inside a Link: a small mark that shows the press was received while its page is on the way. It takes no room, and
 * waits a moment before it appears, so a page that is already here never flashes it. */
export function LinkPending() {
  const { pending } = useLinkStatus();
  return <i className={pending ? "linkpending on" : "linkpending"} aria-hidden="true" />;
}
