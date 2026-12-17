import { esES } from "@clerk/localizations/es-ES";
import { ClerkProvider } from "@clerk/nextjs";
import type { Metadata } from "next";
import { hasLocale, NextIntlClientProvider } from "next-intl";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { Archivo, Chivo_Mono } from "next/font/google";
import { notFound } from "next/navigation";

import { CopyStatus } from "@/components/CopyStatus";
import { IconSprite } from "@/components/Icon";
import { Toaster } from "@/components/ui/toast";
import { routing } from "@/i18n/routing";
import { clerkAppearance } from "@/lib/clerk-appearance";

import "../globals.css";

// One family in three voices (display, text, label): the width axis is what tells them apart, so it has to travel.
const archivo = Archivo({ subsets: ["latin"], axes: ["wdth"], style: ["normal", "italic"], variable: "--font-archivo", display: "swap" });
const mono = Chivo_Mono({ subsets: ["latin"], weight: ["400", "500"], variable: "--font-chivo-mono", display: "swap" });

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const t = await getTranslations({ locale: (await params).locale, namespace: "Landing" });
  return {
  title: { default: "empireo", template: "%s · empireo" },
  description: t("title"),
  openGraph: { images: ["/brand/og-image.svg"] },
  };
}

export function generateStaticParams() {
  return routing.locales.map((locale) => ({ locale }));
}

export default async function LocaleLayout({ children, params }: LayoutProps<"/[locale]">) {
  const { locale } = await params;
  if (!hasLocale(routing.locales, locale)) {
    notFound();
  }
  setRequestLocale(locale);

  return (
    <html lang={locale} className={`${archivo.variable} ${mono.variable}`}>
      <body className="ui">
        <ClerkProvider
          appearance={clerkAppearance}
          localization={locale === "es" ? esES : undefined}
          signInUrl={`/${locale}/sign-in`}
          signUpUrl={`/${locale}/sign-up`}
          signInFallbackRedirectUrl={`/${locale}/projects`}
          signUpFallbackRedirectUrl={`/${locale}/projects`}
          afterSignOutUrl={`/${locale}`}
        >
          <NextIntlClientProvider>
            <IconSprite />
            <CopyStatus />
            <a className="skip" href="#main">
              {(await getTranslations("TopBar"))("skip")}
            </a>
            {children}
            <Toaster />
          </NextIntlClientProvider>
        </ClerkProvider>
      </body>
    </html>
  );
}
