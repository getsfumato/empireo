import type { Metadata } from "next";
import { LangSwitch } from "@/components/LangSwitch";
import { SignUp } from "@clerk/nextjs";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { headers } from "next/headers";

import { Lockup } from "@/components/brand/Mark";
import { Plate } from "@/components/Plate";
import { Link } from "@/i18n/navigation";
import { doorAppearance, publicHost, withReturn } from "@/lib/clerk-appearance";

export async function generateMetadata({ params }: PageProps<"/[locale]/sign-up/[[...sign-up]]">): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "Auth" });
  return { title: t("signUp") };
}

/** The same door as sign-in, for a new account. Identity is Clerk's; this page only frames its component. */
export default async function SignUpPage({ params, searchParams }: PageProps<"/[locale]/sign-up/[[...sign-up]]">) {
  const [{ locale }, query] = await Promise.all([params, searchParams]);
  setRequestLocale(locale);
  const t = await getTranslations("Auth");
  return (
    <div className="ui site signin">
      <div className="side">
        <LangSwitch />
        <Link className="wordmark" href="/" aria-label="Empireo">
          <Lockup />
        </Link>
        <div className="art">
          <Plate />
        </div>
      </div>
      <div className="door">
        <main id="main" className="clerk">
          <div className="form">
            <SignUp appearance={doorAppearance} path={`/${locale}/sign-up`} signInUrl={`/${locale}/sign-in`} />
          </div>
          <p className="alt">
            {t("haveAccount")} <Link href={withReturn("/sign-in", query.redirect_url, publicHost(await headers()))}>{t("signIn")}</Link>
          </p>
        </main>
      </div>
    </div>
  );
}
