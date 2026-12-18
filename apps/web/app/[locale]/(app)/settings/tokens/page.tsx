import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { Tokens, type Token } from "@/components/Tokens";
import type { Locale } from "@/i18n/routing";
import { apiFetch } from "@/lib/api";
import { requireOnboarded } from "@/lib/session";

const REGISTRY_HOST = process.env.NEXT_PUBLIC_EMPIREO_REGISTRY_HOST ?? "localhost:5050";


export async function generateMetadata({ params }: PageProps<"/[locale]/settings/tokens">): Promise<Metadata> {
  const { locale } = await params;
  return { title: (await getTranslations({ locale, namespace: "Tokens" }))("heading") };
}

export default async function TokensPage({ params }: PageProps<"/[locale]/settings/tokens">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const me = await requireOnboarded(locale as Locale);
  const t = await getTranslations("Tokens");
  const tokens = await apiFetch<Token[]>("/me/tokens");
  return (
    <>
      <header className="pagehead">
        <div>
          <h1 className="title">{t("heading")}</h1>
          <p className="read">{t("lede")}</p>
        </div>
      </header>
      <Tokens initial={tokens} handle={me.handle ?? ""} registryHost={REGISTRY_HOST} />
    </>
  );
}
