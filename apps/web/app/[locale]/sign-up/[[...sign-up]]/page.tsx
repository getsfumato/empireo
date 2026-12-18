import { LangSwitch } from "@/components/LangSwitch";
import { SignUp } from "@clerk/nextjs";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { Lockup } from "@/components/brand/Mark";
import { Plate } from "@/components/Plate";
import { Link } from "@/i18n/navigation";
import { doorAppearance } from "@/lib/clerk-appearance";

/** The same door as sign-in, for a new account. Identity is Clerk's; this page only frames its component. */
export default async function SignUpPage({ params }: PageProps<"/[locale]/sign-up/[[...sign-up]]">) {
  const { locale } = await params;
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
          <h1>{t("signUp")}</h1>
          <p>{t("signUpLede")}</p>
          <div className="form">
            <SignUp appearance={doorAppearance} path={`/${locale}/sign-up`} signInUrl={`/${locale}/sign-in`} />
          </div>
          <p className="alt">
            {t("haveAccount")} <Link href="/sign-in">{t("signIn")}</Link>
          </p>
        </main>
      </div>
    </div>
  );
}
