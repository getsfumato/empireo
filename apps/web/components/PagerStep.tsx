"use client";

import { Link } from "@/i18n/navigation";

import { Icon } from "./Icon";
import { LinkPending } from "./LinkPending";

/** One step of a pager. At the end of the way it stays the same link, marked as disabled, so whoever got there with the
 * keyboard keeps the focus. */
export function PagerStep({ href, label, icon, open }: { href: string; label: string; icon: "left" | "right"; open: boolean }) {
  return (
    <Link className="btn sm sq" href={href} aria-label={label} title={label} scroll={false} aria-disabled={open ? undefined : "true"} onClick={open ? undefined : (e) => e.preventDefault()}>
      <Icon name={icon} size={14} />
      <LinkPending />
    </Link>
  );
}
