import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { NewProjectForm } from "@/components/NewProjectForm";
import type { Locale } from "@/i18n/routing";
import { requireOnboarded } from "@/lib/session";

const REGISTRY_HOST = process.env.NEXT_PUBLIC_EMPIREO_REGISTRY_HOST ?? "localhost:5050";

export async function generateMetadata({ params }: PageProps<"/[locale]/new/project">): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "NewProject" });
  return { title: t("title") };
}

export default async function NewProjectPage({ params }: PageProps<"/[locale]/new/project">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const me = await requireOnboarded(locale as Locale);
  const t = await getTranslations("NewProject");
  return (
    <main id="main" className="forge page norail narrow">
      <div className="content">
        <header className="pagehead">
          <div>
            <h1 className="title">{t("title")}</h1>
            <p className="read">{t("lede")}</p>
          </div>
        </header>
        <NewProjectForm handle={me.handle ?? ""} registryHost={REGISTRY_HOST} />
      </div>
    </main>
  );
}
