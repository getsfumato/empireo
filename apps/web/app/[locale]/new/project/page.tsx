import { getTranslations, setRequestLocale } from "next-intl/server";

import { NewProjectForm } from "@/components/NewProjectForm";
import { Runhead } from "@/components/Runhead";
import type { Locale } from "@/i18n/routing";
import { requireOnboarded } from "@/lib/session";

export default async function NewProjectPage({ params }: PageProps<"/[locale]/new/project">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const me = await requireOnboarded(locale as Locale);
  const t = await getTranslations("NewProject");
  return (
    <main id="main" className="folio two">
      <div className="margin">
        <Runhead head="PARADISO · II · LUNA" plate="flags" />
      </div>
      <div className="text">
        <div className="entry">
          <h1>{t("title")}</h1>
          <p className="read">{t("lede")}</p>
        </div>
        <NewProjectForm handle={me.handle ?? ""} />
      </div>
    </main>
  );
}
