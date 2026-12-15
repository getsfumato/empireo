import { getTranslations, setRequestLocale } from "next-intl/server";

import { OnboardingForm } from "@/components/OnboardingForm";
import { Runhead } from "@/components/Runhead";
import { redirect } from "@/i18n/navigation";
import type { Locale } from "@/i18n/routing";
import { requireUser } from "@/lib/session";

const REGISTRY_HOST = process.env.NEXT_PUBLIC_EMPIREO_REGISTRY_HOST ?? "localhost:5050";

/** One question, then a confirmation in the same folio: the handle becomes the registry namespace and the
 * trust-root subject (empireo.sh/<handle>). It is chosen once. */
export default async function OnboardingPage({ params }: PageProps<"/[locale]/onboarding">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const me = await requireUser(locale as Locale);
  if (me.onboarded) redirect({ href: "/projects", locale: locale as Locale });
  const t = await getTranslations("Onboarding");
  // Prefer the GitHub login, then the name Clerk knows (its username when there is no first/last name), then the mailbox.
  const raw = me.github_login ?? me.display_name ?? me.email?.split("@")[0] ?? "";
  const suggested = raw.toLowerCase().replace(/[^a-z0-9._-]+/g, "-").replace(/^-+|-+$/g, "");

  return (
    <main id="main" className="folio two">
      <div className="margin">
        <Runhead head="LA PORTA" plate="key" />
      </div>
      <div className="text">
        <div className="entry">
          <h1>{t("title")}</h1>
          <p className="read">{t("lede")}</p>
        </div>
        <OnboardingForm suggested={suggested} registryHost={REGISTRY_HOST} />
      </div>
    </main>
  );
}
