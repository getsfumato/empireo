"use client";

import { useTranslations } from "next-intl";
import { useSearchParams } from "next/navigation";

import { useRouter } from "@/i18n/navigation";

import { Icon } from "./Icon";
import { Menu, MenuContent, MenuLabel, MenuRadioGroup, MenuRadioItem, MenuTrigger } from "./ui/menu";

/** Which tag the brain is read at: the default tag, a branch (br.*) or a release. Choosing one navigates to ?tag=.
 * With a single tag there is nothing to choose, and it only says which one is being read. */
export function TagSelect({ base, tags, defaultTag }: { base: string; tags: { tag: string; branch: string | null }[]; defaultTag: string }) {
  const t = useTranslations("Brain");
  const router = useRouter();
  const current = useSearchParams().get("tag") || defaultTag;
  const kind = (tg: { branch: string | null }) => tg.branch ?? t("release");
  const shown = tags.find((tg) => tg.tag === current) ?? tags[0];
  if (!shown) return null;
  const label = (
    <>
      <Icon name="tag" size={13} />
      <span>
        {shown.tag} · {kind(shown)}
      </span>
    </>
  );
  if (tags.length < 2) return <span className="sel still">{label}</span>;
  return (
    <Menu>
      <MenuTrigger asChild>
        <button className="sel" type="button" aria-label={`${t("tagSelect")}: ${shown.tag}`}>
          {label}
          <Icon name="down" size={13} />
        </button>
      </MenuTrigger>
      <MenuContent aria-label={t("tagSelect")}>
        <MenuLabel>{t("tags")}</MenuLabel>
        <MenuRadioGroup value={current} onValueChange={(tag) => router.push(tag === defaultTag ? base : `${base}?tag=${encodeURIComponent(tag)}`)}>
          {tags.map((tg) => (
            <MenuRadioItem key={tg.tag} value={tg.tag}>
              <Icon name="tag" size={14} />
              <code>{tg.tag}</code>
              {tg.tag === current ? <Icon name="check" size={14} /> : null}
              <span className="end">{kind(tg)}</span>
            </MenuRadioItem>
          ))}
        </MenuRadioGroup>
      </MenuContent>
    </Menu>
  );
}
