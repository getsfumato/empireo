import { setRequestLocale } from "next-intl/server";

import { SettingsNav } from "@/components/SettingsNav";
import type { Locale } from "@/i18n/routing";
import { requireOnboarded } from "@/lib/session";

export default async function SettingsLayout({ children, params }: LayoutProps<"/[locale]/settings">) {
  const { locale } = await params;
  setRequestLocale(locale);
  await requireOnboarded(locale as Locale);
  return (
    <main className="folio two">
      <div className="margin">
        <div className="runhead">
          PARADISO · XXIV · <b>LA CHIAVE</b>
        </div>
        <div className="marginal">
          <SettingsNav />
        </div>
      </div>
      <div className="text">{children}</div>
    </main>
  );
}
