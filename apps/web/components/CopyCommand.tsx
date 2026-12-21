"use client";

import { useTranslations } from "next-intl";
import { Fragment } from "react";

import { Icon } from "./Icon";
import { useCopied } from "./useCopied";

/** A command ready to paste. `what` names it for assistive technology ("Copy pull command"), since every copy
 * button on a page otherwise reads as the same "Copy". */
export function CopyCommand({ command, pre = false, what }: { command: string; pre?: boolean; what?: string }) {
  const t = useTranslations("Common");
  const [copied, flash] = useCopied();
  async function copy() {
    try {
      await navigator.clipboard.writeText(command);
      flash();
    } catch {
      /* the selection fallback: the text is visible and selectable */
    }
  }
  const Tag = pre ? "pre" : "div";
  return (
    <Tag className={`cmd${pre ? " stack" : ""}`}>
      <code>{breakable(command)}</code>
      <button className={copied ? "btn sm done" : "btn sm"} type="button" onClick={copy} aria-label={what && !copied ? t("copyWhat", { what }) : undefined}>
        <Icon name={copied ? "check" : "copy"} size={13} />
        <span aria-live="polite">{copied ? t("copied") : t("copy")}</span>
      </button>
    </Tag>
  );
}

/** Where a long command may wrap: after a path's slash, never inside a hyphenated word (a reference's
 * `facultad-simulacion` broken at its hyphen reads as a typographic hyphen). The copy is `command` itself, untouched. */
function breakable(command: string) {
  return command.split("/").map((seg, i) => (
    <Fragment key={i}>
      {i ? (
        <>
          /<wbr />
        </>
      ) : null}
      {seg.split(/(\S+-\S*)/).map((part, j) => (j % 2 ? <span key={j} className="nb">{part}</span> : part))}
    </Fragment>
  ));
}
