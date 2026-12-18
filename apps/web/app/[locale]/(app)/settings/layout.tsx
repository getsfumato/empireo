import { setRequestLocale } from "next-intl/server";

import { SettingsNav } from "@/components/SettingsNav";
import type { Locale } from "@/i18n/routing";
import { requireOnboarded } from "@/lib/session";

export default async function SettingsLayout({ children, params }: LayoutProps<"/[locale]/settings">) {
  const { locale } = await params;
  setRequestLocale(locale);
  await requireOnboarded(locale as Locale);
  return (
    <main id="main" className="forge page settings">
      <SettingsNav />
      <div className="content">{children}</div>
    </main>
  );
}
