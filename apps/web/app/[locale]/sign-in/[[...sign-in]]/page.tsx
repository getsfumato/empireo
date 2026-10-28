import { SignIn } from "@clerk/nextjs";
import { getTranslations, setRequestLocale } from "next-intl/server";

export default async function SignInPage({ params }: PageProps<"/[locale]/sign-in/[[...sign-in]]">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("Landing");
  return (
    <main id="main" className="landing">
      <section className="signin clerk" aria-label={t("signIn")}>
        <SignIn path={`/${locale}/sign-in`} signUpUrl={`/${locale}/sign-up`} />
      </section>
    </main>
  );
}
