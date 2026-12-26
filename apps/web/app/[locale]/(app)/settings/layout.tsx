import { setRequestLocale } from "next-intl/server";

import { SettingsNav } from "@/components/SettingsNav";

/** The settings menu beside the section being read. It asks nothing of the API, so the menu is there at once; every
 * page under it calls `requireOnboarded` itself. */
export default async function SettingsLayout({ children, params }: LayoutProps<"/[locale]/settings">) {
  const { locale } = await params;
  setRequestLocale(locale);
  return (
    <main id="main" className="forge page settings">
      <SettingsNav />
      <div className="content">{children}</div>
    </main>
  );
}
