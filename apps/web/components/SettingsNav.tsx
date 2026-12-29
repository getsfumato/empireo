"use client";

import { useTranslations } from "next-intl";
import { useSelectedLayoutSegment } from "next/navigation";

import { Link } from "@/i18n/navigation";

import { Icon } from "./Icon";
import { KeepCurrentInView } from "./KeepCurrentInView";
import { LinkPending } from "./LinkPending";

/** The active item comes from the selected layout segment: the same answer on the server and in the browser,
 * which a pathname comparison is not (it hydrated differently). */
export function SettingsNav() {
  const t = useTranslations("Settings");
  const segment = useSelectedLayoutSegment();
  const items = [
    { segment: "profile", href: "/settings/profile", label: t("profile"), icon: "user" },
    { segment: "account", href: "/settings/account", label: t("account"), icon: "sliders" },
    { segment: "billing", href: "/settings/billing", label: t("billing"), icon: "card" },
    { segment: "keys", href: "/settings/keys", label: t("keys"), icon: "key" },
    { segment: "signing", href: "/settings/signing", label: t("signing"), icon: "key" },
    { segment: "tokens", href: "/settings/tokens", label: t("tokens"), icon: "lock" },
    { segment: "registries", href: "/settings/registries", label: t("registries"), icon: "layers" },
  ] as const;
  return (
    <nav className="sidenav" aria-label={t("title")}>
      {items.map((item) => (
        <Link key={item.href} href={item.href} aria-current={segment === item.segment ? "page" : undefined}>
          <Icon name={item.icon} size={15} />
          {item.label}
          <LinkPending />
        </Link>
      ))}
      <KeepCurrentInView />
    </nav>
  );
}
