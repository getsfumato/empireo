import { getTranslations, setRequestLocale } from "next-intl/server";

import { OnboardingForm } from "@/components/OnboardingForm";
import { redirect } from "@/i18n/navigation";
import type { Locale } from "@/i18n/routing";
import { requireUser } from "@/lib/session";

/** One question before anything else: the handle, which becomes the registry namespace and the trust-root
 * subject (empireo.sh/<handle>). It is chosen once. */
export default async function OnboardingPage({ params }: PageProps<"/[locale]/onboarding">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const me = await requireUser(locale as Locale);
  if (me.onboarded) redirect({ href: "/projects", locale: locale as Locale });
  const t = await getTranslations("Onboarding");
  const suggested = (me.github_login ?? me.email?.split("@")[0] ?? "").toLowerCase().replace(/[^a-z0-9._-]+/g, "-").replace(/^-+|-+$/g, "");

  return (
    <main className="folio two">
      <div className="margin">
        <div className="runhead">
          PARADISO · I · <b>LA PORTA</b>
        </div>
      </div>
      <div className="text">
        <div className="entry">
          <h1>{t("title")}</h1>
          <p className="read">{t("lede")}</p>
        </div>
        <OnboardingForm suggested={suggested} />
      </div>
    </main>
  );
}
