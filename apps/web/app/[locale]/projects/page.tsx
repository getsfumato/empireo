import { getTranslations, setRequestLocale } from "next-intl/server";

import { Link } from "@/i18n/navigation";
import type { Locale } from "@/i18n/routing";
import { requireOnboarded } from "@/lib/session";

/** The dashboard. Projects and brains arrive with the registry (phase 4); until then this is the home of a
 * signed-in user: their handle, their keys and tokens, and what to do next. */
export default async function ProjectsPage({ params }: PageProps<"/[locale]/projects">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const me = await requireOnboarded(locale as Locale);
  const t = await getTranslations("Projects");

  return (
    <main className="folio">
      <div className="margin">
        <div className="runhead">
          PARADISO · XXII · <b>STELLE FISSE</b>
        </div>
      </div>
      <div className="text">
        <div className="entry">
          <h1>{t("title")}</h1>
          <p className="read">{t("lede", { handle: me.handle ?? "" })}</p>
        </div>
        <div className="empty">
          <h2 className="sc">{t("emptyTitle")}</h2>
          <p className="read">{t("emptyBody")}</p>
        </div>
      </div>
      <aside className="gloss">
        <section>
          <h2 className="sc">{t("you")}</h2>
          <p>
            <span className="handle">{me.handle}</span>
            <br />
            <span className="muted">{me.email ?? ""}</span>
          </p>
        </section>
        <section>
          <h2 className="sc">{t("account")}</h2>
          <p>
            <Link href="/settings/keys">{t("keys")}</Link>
            <br />
            <Link href="/settings/tokens">{t("tokens")}</Link>
          </p>
        </section>
      </aside>
    </main>
  );
}
