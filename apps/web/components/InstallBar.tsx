"use client";

import { useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";

import type { InstallOut } from "@/lib/api";
import { clientApi } from "@/lib/client-api";

import { InstallStatus } from "./InstallStatus";

/** The row under the tabs for the install of the tag being read. The layout above it cannot see ?tag=, so it hands
 * over the default tag's install; on a page that reads another tag the row asks the API for that tag's own. */
export function InstallBar({ path, defaultTag, initial, canStart }: { path: string; defaultTag: string; initial: InstallOut | null; canStart: boolean }) {
  const read = useSearchParams().get("tag") || defaultTag;
  const atDefault = read === defaultTag;
  const [other, setOther] = useState<{ tag: string; install: InstallOut } | null>(null);

  useEffect(() => {
    if (atDefault) return;
    let cancelled = false;
    clientApi<InstallOut>(`${path}/install?tag=${encodeURIComponent(read)}`)
      .then((install) => !cancelled && setOther({ tag: read, install }))
      // an unknown tag or an API that is down: the page under the row already says what it can
      .catch(() => !cancelled && setOther(null));
    return () => {
      cancelled = true;
      // leaving the tag forgets its install, so coming back starts from a fresh read and never from a stale state
      setOther(null);
    };
  }, [atDefault, path, read]);

  const install = atDefault ? initial : other?.tag === read ? other.install : null;
  if (!install || install.state === "ready") return null;
  return (
    <div className="installbar">
      <InstallStatus key={read} path={path} tag={atDefault ? undefined : read} initial={install} canStart={canStart} />
    </div>
  );
}
