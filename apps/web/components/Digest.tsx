"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { Link } from "@/i18n/navigation";

import { announceCopy } from "./CopyStatus";
import { Icon } from "./Icon";

/** A digest or fingerprint cut to `n` characters, the full value in the title. With `href` the cut is a link (to the
 * snapshot in the history) and copying is the small button beside it; without, the cut itself copies. Either way the
 * accessible name is the cut, not the 71 characters: a screen reader announces what a sighted reader sees. */
export function Digest({ value, n = 12, bold = false, href }: { value: string; n?: number; bold?: boolean; href?: string }) {
  const t = useTranslations("Common");
  const [copied, setCopied] = useState(false);
  const shown = value.replace(/^sha256:/, "").slice(0, n);
  async function copy() {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      announceCopy(t("copied"));
      setTimeout(() => setCopied(false), 1400);
    } catch {
      /* the full value is still the title */
    }
  }
  const text = bold ? <b>{shown}</b> : shown;
  if (href) {
    return (
      <span className="digest linked">
        <Link href={href} title={value}>
          {text}…
        </Link>
        <button type="button" className={copied ? "digcopy done" : "digcopy"} title={value} aria-label={t("copyWhat", { what: `${shown}…` })} onClick={copy}>
          <Icon name={copied ? "check" : "copy"} size={12} />
        </button>
      </span>
    );
  }
  return (
    <button type="button" className={copied ? "digest copy done" : "digest copy"} title={value} aria-label={t("copyWhat", { what: `${shown}…` })} onClick={copy}>
      <span>{text}…</span>
      <Icon name={copied ? "check" : "copy"} size={12} />
    </button>
  );
}
