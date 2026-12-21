"use client";

import { useTranslations } from "next-intl";
import { useSearchParams } from "next/navigation";
import { useEffect, useRef } from "react";

import { CopyCommand } from "./CopyCommand";
import { Icon } from "./Icon";

/** "Pull": the pull command for the tag being read, behind one button. A disclosure, so it works before any script
 * runs; the script only closes it on Escape or on a press outside. The tag comes from the address, which anyone can
 * write: only one of the brain's own tags is put in the command, and it is quoted for the shell besides. */
export function InstallAction({ reference, defaultTag, tags }: { reference: string; defaultTag: string; tags: string[] }) {
  const t = useTranslations("Brain");
  const asked = useSearchParams().get("tag");
  const tag = asked && tags.includes(asked) ? asked : defaultTag;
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
        <span>{t("install")}</span>
        <Icon name="down" size={13} />
      </summary>
      <div className="pop">
        <p>{t("installHint")}</p>
        <CopyCommand command={`vitruvio dist pull ${shellWord(reference)} --tag ${shellWord(tag)}`} what={t("pullCommand")} />
      </div>
    </details>
  );
}

/** A word the shell reads as itself: left bare when it holds only characters no shell treats specially, else single
 * quoted with any single quote closed, escaped and reopened. */
export function shellWord(word: string): string {
  if (/^[A-Za-z0-9._:/@+=-]+$/.test(word)) return word;
  return `'${word.replaceAll("'", `'\\''`)}'`;
}
