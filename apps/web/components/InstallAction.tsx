"use client";

import { useTranslations } from "next-intl";
import { useSearchParams } from "next/navigation";
import { useEffect, useRef } from "react";

import { CopyCommand } from "./CopyCommand";
import { Icon } from "./Icon";

/** "Pull": the pull command for the tag being read, behind one button. A disclosure, so it works before any script
 * runs; the script only closes it on Escape or on a press outside. The tag comes from the address, which anyone can
 * write: only one of the brain's own tags is put in the command, and only when it and the reference are plain words
 * (pullCommand). */
export function InstallAction({ reference, defaultTag, tags }: { reference: string; defaultTag: string; tags: string[] }) {
  const t = useTranslations("Brain");
  const asked = useSearchParams().get("tag");
  const tag = asked && tags.includes(asked) ? asked : defaultTag;
  const command = pullCommand(reference, tag);
  const details = useRef<HTMLDetailsElement>(null);
  useEffect(() => {
    const el = details.current;
    if (!el) return;
    const onPointer = (e: PointerEvent) => {
      if (el.open && !el.contains(e.target as Node)) el.open = false;
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && el.open) {
        el.open = false;
        el.querySelector("summary")?.focus();
      }
    };
    document.addEventListener("pointerdown", onPointer);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("pointerdown", onPointer);
      document.removeEventListener("keydown", onKey);
    };
  }, []);
  return (
    <details className="install" ref={details}>
      <summary className="btn">
        <Icon name="download" size={15} />
        <span>{t("pullButton")}</span>
        <Icon name="down" size={13} />
      </summary>
      <div className="pop">
        <p>{t("installHint")}</p>
        {command ? <CopyCommand command={command} what={t("pullCommand")} /> : <p className="muted">{t("pullUnavailable")}</p>}
      </div>
    </details>
  );
}

/** An OCI repository (lowercase host, optional port, path) and an OCI tag (distribution spec). The API stores nothing
 * else (LinkIn, BrainPatch), and a brain stored before it did is shown no command at all. */
const REFERENCE = /^[a-z0-9.-]+(?::[0-9]+)?(?:\/[a-z0-9._-]+)+$/;
const TAG = /^[A-Za-z0-9_][A-Za-z0-9._-]{0,127}$/;

/** The pull command, or null when the reference or the tag is not one a shell, any shell, reads as plain words: only
 * letters, digits and . _ - : / are allowed, none of which cmd.exe, PowerShell or a POSIX shell act on, and neither
 * may start with "-". */
export function pullCommand(reference: string, tag: string): string | null {
  if (!REFERENCE.test(reference) || !TAG.test(tag)) return null;
  return `vitruvio dist pull ${reference} --tag ${tag}`;
}
