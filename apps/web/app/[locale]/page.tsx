import { SignIn } from "@clerk/nextjs";
import { auth } from "@clerk/nextjs/server";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { redirect } from "@/i18n/navigation";
import type { Locale } from "@/i18n/routing";

/** The landing: the stacked lockup, one line, and the ways in. Signed-in visitors go straight to their projects. */
export default async function HomePage({ params }: PageProps<"/[locale]">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const { isAuthenticated } = await auth();
  if (isAuthenticated) redirect({ href: "/projects", locale: locale as Locale });
  const t = await getTranslations("Landing");

  return (
    <main id="main" className="landing">
      <section className="hero">
        <div className="logo">
          {/* eslint-disable-next-line @next/next/no-img-element -- fixed-colour SVG */}
          <img src="/brand/lockup-v-on-pitch.svg" alt="empireo" width={686} height={457} />
        </div>
        <p className="read lit" style={{ fontSize: "1.25rem" }}>
          {t("tagline")}
        </p>
        <p className="read">{t("lede")}</p>
      </section>
      <section className="signin clerk" aria-label={t("signIn")}>
        <SignIn routing="hash" signUpUrl={`/${locale}/sign-up`} />
      </section>
    </main>
  );
}
