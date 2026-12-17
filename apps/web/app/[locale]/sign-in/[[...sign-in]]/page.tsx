import { LangSwitch } from "@/components/LangSwitch";
import { SignIn } from "@clerk/nextjs";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { Lockup } from "@/components/brand/Mark";
import { Plate } from "@/components/Plate";
import { Link } from "@/i18n/navigation";
import { doorAppearance } from "@/lib/clerk-appearance";

/** The door: the lockup and the plate on one side, Clerk's form on the other. Identity is Clerk's; this page only
 * frames its component. */
export default async function SignInPage({ params }: PageProps<"/[locale]/sign-in/[[...sign-in]]">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("Auth");
  return (
    <div className="ui site signin">
      <div className="side">
        <LangSwitch />
        <Link className="wordmark" href="/" aria-label="empireo">
          <Lockup />
        </Link>
        <div className="art">
          <Plate />
        </div>
      </div>
      <div className="door">
        <main id="main" className="clerk">
          <h1>{t("signIn")}</h1>
          <p>{t("signInLede")}</p>
          <div className="form">
            <SignIn appearance={doorAppearance} path={`/${locale}/sign-in`} signUpUrl={`/${locale}/sign-up`} />
          </div>
          <p className="alt">
            {t("noAccount")} <Link href="/sign-up">{t("signUp")}</Link>
          </p>
        </main>
      </div>
    </div>
  );
}
