"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

/** A digest or fingerprint cut to `n` characters, with the full value one click (or Enter) away: it copies the whole
 * thing and says so to assistive technology. The cut never hides the value: it is the button's accessible name. */
export function Digest({ value, n = 12, bold = false }: { value: string; n?: number; bold?: boolean }) {
  const t = useTranslations("Common");
  const [copied, setCopied] = useState(false);
  const shown = value.replace(/^sha256:/, "").slice(0, n);
  async function copy() {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      setTimeout(() => setCopied(false), 1600);
    } catch {
      /* the full value is still the title and the accessible name */
    }
  }
  return (
    <button type="button" className="digest copyable" title={value} aria-label={`${t("copy")} ${value}`} onClick={copy}>
      {bold ? <b>{shown}</b> : shown}…<span className="copied" aria-live="polite">{copied ? t("copied") : ""}</span>
    </button>
  );
}
