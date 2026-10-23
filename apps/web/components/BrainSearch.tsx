"use client";

import { useTranslations } from "next-intl";

import { Icon } from "./Icon";

/** A plain GET form: the search page reads ?q=. */
export function BrainSearch({ action, initial = "" }: { action: string; initial?: string }) {
  const t = useTranslations("Search");
  return (
    <form className="search" action={action} method="get" role="search">
      <Icon name="search" />
      <input type="search" name="q" defaultValue={initial} placeholder={t("placeholder")} aria-label={t("placeholder")} />
    </form>
  );
}
