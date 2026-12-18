import { ClerkProvider } from "@clerk/nextjs";
import type { Metadata } from "next";
import { hasLocale, NextIntlClientProvider } from "next-intl";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { Geist, Geist_Mono } from "next/font/google";
import { notFound } from "next/navigation";

import { CopyStatus } from "@/components/CopyStatus";
import { IconSprite } from "@/components/Icon";
import { Toaster } from "@/components/ui/toast";
import { routing } from "@/i18n/routing";
import { clerkAppearance } from "@/lib/clerk-appearance";
import { clerkLocalization } from "@/lib/clerk-localization";
import { SITE } from "@/lib/site";

import "../globals.css";

// One plain sans for everything and its mono for commands, digests and counts.
const sans = Geist({ subsets: ["latin"], variable: "--font-geist", display: "swap" });
const mono = Geist_Mono({ subsets: ["latin"], weight: ["400", "500"], variable: "--font-geist-mono", display: "swap" });

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const t = await getTranslations({ locale: (await params).locale, namespace: "Landing" });
  return {
    metadataBase: SITE,
    title: { default: "Empireo", template: "%s · Empireo" },
    description: t("lede"),
    openGraph: { siteName: "Empireo", type: "website" },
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
  const auth = await getTranslations("Auth");
  const localization = clerkLocalization(locale, {
    signIn: auth("signIn"),
    signInLede: auth("signInLede"),
    signUp: auth("signUp"),
    signUpLede: auth("signUpLede"),
  });

  return (
    <html lang={locale} className={`${sans.variable} ${mono.variable}`}>
      <body className="ui">
        <ClerkProvider
          appearance={clerkAppearance}
          localization={localization}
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
