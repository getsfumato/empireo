"use client";

import { useTranslations } from "next-intl";
import { useSearchParams } from "next/navigation";
import { useEffect, useRef } from "react";

import { CopyCommand } from "./CopyCommand";
import { Icon } from "./Icon";

/** "Install": the pull command for the tag being read, behind one button. A disclosure, so it works before any
 * script runs; the script only closes it on Escape or on a press outside. */
export function InstallAction({ reference, defaultTag }: { reference: string; defaultTag: string }) {
  const t = useTranslations("Brain");
  const tag = useSearchParams().get("tag") || defaultTag;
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
        <CopyCommand command={`vitruvio dist pull ${reference} --tag ${tag}`} what={t("pullCommand")} />
      </div>
    </details>
  );
}
