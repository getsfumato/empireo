"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { Icon } from "./Icon";

export function CopyCommand({ command, pre = false }: { command: string; pre?: boolean }) {
  const t = useTranslations("Common");
  const [copied, setCopied] = useState(false);
  async function copy() {
    try {
      await navigator.clipboard.writeText(command);
      setCopied(true);
      setTimeout(() => setCopied(false), 1600);
    } catch {
      /* the selection fallback: the text is visible and selectable */
    }
  }
  const Tag = pre ? "pre" : "div";
  return (
    <Tag className={`cmd${pre ? " stack" : ""}`}>
      <code>{command}</code>
      <button className="btn sm" type="button" onClick={copy}>
        <Icon name="copy" /> <span aria-live="polite">{copied ? t("copied") : t("copy")}</span>
      </button>
    </Tag>
  );
}
