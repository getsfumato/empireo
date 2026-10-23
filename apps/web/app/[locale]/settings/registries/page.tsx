import { getTranslations, setRequestLocale } from "next-intl/server";

import { Credentials, type Credential } from "@/components/Credentials";
import type { Locale } from "@/i18n/routing";
import { apiFetch } from "@/lib/api";
import { requireOnboarded } from "@/lib/session";

export default async function RegistriesPage({ params }: PageProps<"/[locale]/settings/registries">) {
  const { locale } = await params;
  setRequestLocale(locale);
  await requireOnboarded(locale as Locale);
  const t = await getTranslations("Registries");
  const rows = await apiFetch<Credential[]>("/me/registry-credentials");
  return (
    <>
      <div className="entry">
        <h1>{t("heading")}</h1>
        <p className="read">{t("lede")}</p>
      </div>
      <Credentials initial={rows} />
    </>
  );
}
