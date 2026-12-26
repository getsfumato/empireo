import type { Metadata } from "next";
import { getFormatter, getTranslations, setRequestLocale } from "next-intl/server";

import { ProfileForm } from "@/components/ProfileForm";
import type { Locale } from "@/i18n/routing";
import { requireOnboarded } from "@/lib/session";

const REGISTRY_HOST = process.env.NEXT_PUBLIC_EMPIREO_REGISTRY_HOST ?? "localhost:5050";

export async function generateMetadata({ params }: PageProps<"/[locale]/settings/profile">): Promise<Metadata> {
  const { locale } = await params;
  return { title: (await getTranslations({ locale, namespace: "Profile" }))("heading") };
}

/** Who you are to the people you share brains with: a photo and a name you can change, and the handle, which you
 * cannot, with what it names. */
export default async function ProfilePage({ params }: PageProps<"/[locale]/settings/profile">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const me = await requireOnboarded(locale as Locale);
  const t = await getTranslations("Profile");
  const format = await getFormatter();
  const handle = me.handle ?? "";
  const facts = [
    { name: t("handle"), value: `@${handle}` },
    { name: t("namespace"), value: `${REGISTRY_HOST}/${handle}` },
    { name: t("subject"), value: `empireo.studio/${handle}` },
  ];
  return (
    <>
      <header className="pagehead">
        <div>
          <h1 className="title">{t("heading")}</h1>
          <p className="read">{t("lede")}</p>
        </div>
      </header>
      <ProfileForm handle={handle} />
      <section className="plain setblock">
        <h2>{t("fixed")}</h2>
        <p className="muted">{t("fixedWhy")}</p>
        <dl className="deflist">
          {facts.map((fact) => (
            <div key={fact.name}>
              <dt>{fact.name}</dt>
              <dd className="mono wrap">{fact.value}</dd>
            </div>
          ))}
          <div>
            <dt>{t("since")}</dt>
            <dd>{format.dateTime(new Date(me.created_at), { dateStyle: "long" })}</dd>
          </div>
        </dl>
      </section>
    </>
  );
}
