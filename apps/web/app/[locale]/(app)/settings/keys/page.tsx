import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { SshKeys, type SshKey } from "@/components/SshKeys";
import type { Locale } from "@/i18n/routing";
import { apiFetch } from "@/lib/api";
import { requireOnboarded } from "@/lib/session";


export async function generateMetadata({ params }: PageProps<"/[locale]/settings/keys">): Promise<Metadata> {
  const { locale } = await params;
  return { title: (await getTranslations({ locale, namespace: "Keys" }))("heading") };
}

export default async function KeysPage({ params }: PageProps<"/[locale]/settings/keys">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const me = await requireOnboarded(locale as Locale);
  const t = await getTranslations("Keys");
  const keys = await apiFetch<SshKey[]>("/me/ssh-keys");
  return (
    <>
      <header className="pagehead">
        <div>
          <h1 className="title">{t("heading")}</h1>
          <p className="read">{t("lede")}</p>
        </div>
      </header>
      <SshKeys initial={keys} githubLogin={me.github_login} handle={me.handle ?? ""} />
    </>
  );
}
