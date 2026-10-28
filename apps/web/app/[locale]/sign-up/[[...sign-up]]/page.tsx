import { SignUp } from "@clerk/nextjs";
import { getTranslations, setRequestLocale } from "next-intl/server";

export default async function SignUpPage({ params }: PageProps<"/[locale]/sign-up/[[...sign-up]]">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("Landing");
  return (
    <main id="main" className="landing">
      <section className="signin clerk" aria-label={t("signUp")}>
        <SignUp path={`/${locale}/sign-up`} signInUrl={`/${locale}/sign-in`} />
      </section>
    </main>
  );
}
