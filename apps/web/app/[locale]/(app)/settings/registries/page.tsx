import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { Credentials, type Credential, type RegistryOptions } from "@/components/Credentials";
import type { Locale } from "@/i18n/routing";
import { apiFetch } from "@/lib/api";
import { requireOnboarded } from "@/lib/session";


export async function generateMetadata({ params }: PageProps<"/[locale]/settings/registries">): Promise<Metadata> {
  const { locale } = await params;
  return { title: (await getTranslations({ locale, namespace: "Registries" }))("heading") };
}

export default async function RegistriesPage({ params }: PageProps<"/[locale]/settings/registries">) {
  const { locale } = await params;
  setRequestLocale(locale);
  await requireOnboarded(locale as Locale);
  const t = await getTranslations("Registries");
  const [rows, options] = await Promise.all([
    apiFetch<Credential[]>("/me/registry-credentials"),
    apiFetch<RegistryOptions>("/me/registry-credentials/options"),
  ]);
  return (
    <>
      <header className="pagehead">
        <div>
          <h1 className="title">{t("heading")}</h1>
          <p className="read">{t("lede")}</p>
        </div>
      </header>
      <Credentials initial={rows} options={options} />
    </>
  );
}
