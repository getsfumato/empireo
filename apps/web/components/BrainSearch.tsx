"use client";

import Form from "next/form";
import { useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { useEffect, useRef } from "react";

import { QueryInput } from "./QueryInput";
import { SearchMark } from "./SearchMark";

/** A GET form that navigates without reloading the page: the search page reads ?q=. With `shortcut`, "/" focuses it from anywhere on the page that is
 * not already a text field, as the mocks promise with the kbd hint. */
export function BrainSearch({ action, initial = "", shortcut = false, id, placeholder, className = "search" }: { action: string; initial?: string; shortcut?: boolean; id?: string; placeholder?: string; className?: string }) {
  const t = useTranslations("Search");
  const tag = useSearchParams().get("tag");
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (!shortcut) return;
    function onKey(e: KeyboardEvent) {
      // on the search page only its own field listens (TopSearch drops the shortcut there); a field hidden at this width
      // (the top bar's on a narrow screen) lets the key go
      if (e.key !== "/" || e.metaKey || e.ctrlKey || e.altKey || e.defaultPrevented) return;
      if (!input.current || input.current.getClientRects().length === 0) return;
      const el = e.target as HTMLElement | null;
      if (el && (el.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName))) return;
      e.preventDefault();
      input.current?.focus();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [shortcut]);
  return (
    <Form className={className} action={action} role="search">
      {tag ? <input type="hidden" name="tag" value={tag} /> : null}
      <SearchMark />
      <QueryInput inputRef={input} id={id} value={initial} maxLength={500} placeholder={placeholder ?? t("placeholder")} aria-label={placeholder ?? t("placeholder")} aria-keyshortcuts={shortcut ? "/" : undefined} />
      {shortcut ? <kbd aria-hidden="true">/</kbd> : null}
    </Form>
  );
}
