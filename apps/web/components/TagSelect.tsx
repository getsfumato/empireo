"use client";

import { useTranslations } from "next-intl";

import { useRouter } from "@/i18n/navigation";

/** Which tag the overview reads: the default tag, a branch (br.*) or a release. Navigates to ?tag=. */
export function TagSelect({ base, current, tags, defaultTag }: { base: string; current: string; tags: { tag: string; branch: string | null }[]; defaultTag: string }) {
  const t = useTranslations("Brain");
  const router = useRouter();
  if (tags.length < 2) return null;
  return (
    <select
      className="sel"
      aria-label={t("tagSelect")}
      value={current}
      onChange={(e) => router.push(e.target.value === defaultTag ? base : `${base}?tag=${encodeURIComponent(e.target.value)}`)}
    >
      {tags.map((tg) => (
        <option key={tg.tag} value={tg.tag}>
          {tg.tag}
          {tg.branch ? ` · ${tg.branch}` : ` · ${t("release")}`}
        </option>
      ))}
    </select>
  );
}
