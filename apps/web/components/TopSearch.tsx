"use client";

import { useLocale, useTranslations } from "next-intl";
import { useSelectedLayoutSegments } from "next/navigation";
import { useEffect, useState } from "react";

import { BrainSearch } from "./BrainSearch";
import { CommandPalette } from "./CommandPalette";
import { Icon } from "./Icon";
import { TaggedLink } from "./TaggedLink";

/** Segments under [locale] that are pages of their own, not an owner handle. */
const STATIC = new Set(["new", "onboarding", "projects", "settings", "sign-in", "sign-up"]);

const typing = (target: EventTarget | null) => {
  const el = target as HTMLElement | null;
  return !!el && (el.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName));
};

/** The search of the top bar. Inside a brain it searches that brain ("/" focuses it); anywhere else it is the way
 * into the command palette ("/" opens it). ⌘K or Ctrl+K opens the palette from every page. On a phone it is one
 * icon. The address is read from the URL, so the layout above every page can hold it. */
export function TopSearch() {
  const locale = useLocale();
  const t = useTranslations("Search");
  const c = useTranslations("Command");
  const [open, setOpen] = useState(false);
  const segments = useSelectedLayoutSegments().filter((s) => !s.startsWith("(") && !s.startsWith("__"));
  const inBrain = segments.length >= 3 && !STATIC.has(segments[0]);
  const [handle, project, name] = segments.map((s) => decodeURIComponent(s));
  const brain = inBrain ? { base: `/${handle}/${project}/${name}`, name } : null;

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && !e.altKey && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setOpen((now) => !now);
      } else if (!inBrain && e.key === "/" && !e.metaKey && !e.ctrlKey && !e.altKey && !typing(e.target)) {
        e.preventDefault();
        setOpen(true);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [inBrain]);

  return (
    <>
      {brain ? (
        <>
          <BrainSearch action={`/${locale}${brain.base}/search`} placeholder={t("placeholderIn", { brain: brain.name })} shortcut={segments[3] !== "search"} />
          <TaggedLink className="iconbtn searchlink" href={`${brain.base}/search`} aria-label={t("title")}>
            <Icon name="search" size={18} />
          </TaggedLink>
        </>
      ) : (
        <>
          <button className="search asbutton" type="button" onClick={() => setOpen(true)} aria-haspopup="dialog" aria-keyshortcuts="/ Meta+K Control+K">
            <Icon name="search" size={15} />
            <span>{c("trigger")}</span>
            <kbd aria-hidden="true">/</kbd>
          </button>
          <button className="iconbtn searchlink" type="button" onClick={() => setOpen(true)} aria-label={c("title")} aria-haspopup="dialog">
            <Icon name="search" size={18} />
          </button>
        </>
      )}
      <CommandPalette brain={brain} open={open} onOpenChange={setOpen} />
    </>
  );
}
