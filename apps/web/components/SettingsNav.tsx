"use client";

import { useTranslations } from "next-intl";

import { Link, usePathname } from "@/i18n/navigation";

export function SettingsNav() {
  const t = useTranslations("Settings");
  const pathname = usePathname();
  const items = [
    { href: "/settings/keys", label: t("keys") },
    { href: "/settings/tokens", label: t("tokens") },
    { href: "/settings/registries", label: t("registries") },
  ] as const;
  return (
    <nav className="subnav" aria-label={t("title")}>
      {items.map((item) => (
        <Link key={item.href} href={item.href} aria-current={pathname === item.href ? "page" : undefined}>
          {item.label}
        </Link>
      ))}
    </nav>
  );
}
