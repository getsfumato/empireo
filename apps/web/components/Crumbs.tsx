"use client";

import { useLocale, useTranslations } from "next-intl";
import { useSelectedLayoutSegments } from "next/navigation";

import { Link } from "@/i18n/navigation";

import { BrainSearch } from "./BrainSearch";
import { Icon } from "./Icon";

/** Segments under [locale] that are pages of their own, not an owner handle. */
const STATIC = new Set(["new", "onboarding", "projects", "settings", "sign-in", "sign-up"]);

/** The crumbs of the top bar (owner / project / brain), read from the URL so the root layout can hold them, and,
 * inside a brain, the search over that brain. On a phone the ancestors hide, so the brain's own name always shows, and search becomes one icon link. */
export function Crumbs() {
  const locale = useLocale();
  const t = useTranslations("Search");
  const tb = useTranslations("TopBar");
  const segments = useSelectedLayoutSegments().filter((s) => !s.startsWith("(") && !s.startsWith("__"));
  if (segments.length < 2 || STATIC.has(segments[0])) return <span className="spacer" />;
  const [handle, project, brain] = segments.map((s) => decodeURIComponent(s));
  const base = brain ? `/${handle}/${project}/${brain}` : null;
  return (
    <>
      <nav className="crumbs" aria-label={tb("crumbs")}>
        <span className="anc">{handle}</span>
        <span className="sep anc" aria-hidden="true">
          /
        </span>
        {brain ? (
          <Link className="anc" href={`/${handle}/${project}`}>
            {project}
          </Link>
        ) : (
          <b aria-current="page">{project}</b>
        )}
        {brain ? (
          <>
            <span className="sep anc" aria-hidden="true">
              /
            </span>
            <Link href={base!} aria-current={segments.length === 3 ? "page" : undefined}>
              <b>{brain}</b>
            </Link>
          </>
        ) : null}
      </nav>
      <span className="spacer" />
      {base ? (
        <>
          <BrainSearch action={`/${locale}${base}/search`} shortcut />
          <Link className="searchlink" href={`${base}/search`} aria-label={t("title")}>
            <Icon name="search" />
          </Link>
        </>
      ) : null}
    </>
  );
}
