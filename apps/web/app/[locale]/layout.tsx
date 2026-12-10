import { esES } from "@clerk/localizations/es-ES";
import { ClerkProvider } from "@clerk/nextjs";
import type { Metadata } from "next";
import { hasLocale, NextIntlClientProvider } from "next-intl";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { Alegreya, Alegreya_SC, Alegreya_Sans, Chivo_Mono } from "next/font/google";
import { notFound } from "next/navigation";

import { CopyStatus } from "@/components/CopyStatus";
import { IconSprite } from "@/components/Icon";
import { TopBar } from "@/components/TopBar";
import { routing } from "@/i18n/routing";
import { clerkAppearance } from "@/lib/clerk-appearance";

import "../globals.css";

const text = Alegreya({ subsets: ["latin"], weight: ["400", "500", "700"], style: ["normal", "italic"], variable: "--font-text", display: "swap" });
const sc = Alegreya_SC({ subsets: ["latin"], weight: ["400", "500"], variable: "--font-sc", display: "swap" });
const ui = Alegreya_Sans({ subsets: ["latin"], weight: ["400", "500", "700"], variable: "--font-ui", display: "swap" });
const mono = Chivo_Mono({ subsets: ["latin"], weight: ["400"], variable: "--font-mono", display: "swap" });

export const metadata: Metadata = {
  title: { default: "empireo", template: "%s · empireo" },
  description: "A forge for Boltzmann brains.",
  openGraph: { images: ["/brand/og-image.svg"] },
};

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
    <html lang={locale} className={`${text.variable} ${sc.variable} ${ui.variable} ${mono.variable}`}>
      <body>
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
            <TopBar />
            {children}
          </NextIntlClientProvider>
        </ClerkProvider>
      </body>
    </html>
  );
}
