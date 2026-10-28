import { setRequestLocale } from "next-intl/server";

import { Runhead } from "@/components/Runhead";
import { SettingsNav } from "@/components/SettingsNav";
import type { Locale } from "@/i18n/routing";
import { requireOnboarded } from "@/lib/session";

export default async function SettingsLayout({ children, params }: LayoutProps<"/[locale]/settings">) {
  const { locale } = await params;
  setRequestLocale(locale);
  await requireOnboarded(locale as Locale);
  return (
    <main id="main" className="folio two">
      <div className="margin">
        <Runhead head="PARADISO · XXIV · LA CHIAVE" plate="key" />
        <SettingsNav />
      </div>
      <div className="text">{children}</div>
    </main>
  );
}
