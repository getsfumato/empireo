import type { Metadata } from "next";
import { LangSwitch } from "@/components/LangSwitch";
import { SignIn } from "@clerk/nextjs";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { headers } from "next/headers";

import { Lockup } from "@/components/brand/Mark";
import { Plate } from "@/components/Plate";
import { Link } from "@/i18n/navigation";
import { doorAppearance, publicHost, withReturn } from "@/lib/clerk-appearance";

export async function generateMetadata({ params }: PageProps<"/[locale]/sign-in/[[...sign-in]]">): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "Auth" });
  return { title: t("signIn") };
}

/** The door: the lockup and the plate on one side, Clerk's form on the other. Identity is Clerk's; this page only
 * frames its component. */
export default async function SignInPage({ params, searchParams }: PageProps<"/[locale]/sign-in/[[...sign-in]]">) {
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
            <SignIn appearance={doorAppearance} path={`/${locale}/sign-in`} signUpUrl={`/${locale}/sign-up`} />
          </div>
          <p className="alt">
            {t("noAccount")} <Link href={withReturn("/sign-up", query.redirect_url, publicHost(await headers()))}>{t("signUp")}</Link>
          </p>
        </main>
      </div>
    </div>
  );
}
