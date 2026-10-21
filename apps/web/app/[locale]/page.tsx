import { getTranslations, setRequestLocale } from "next-intl/server";

import { Link } from "@/i18n/navigation";
import { routing } from "@/i18n/routing";

import styles from "./page.module.css";

export default async function HomePage({ params }: PageProps<"/[locale]">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("Home");
  const names = await getTranslations("Locale");

  return (
    <main className={styles.stage}>
      <div className={styles.column}>
        <h1 className={styles.wordmark}>empireo</h1>
        <p className={styles.tagline}>{t("tagline")}</p>
        <p className={styles.lede}>{t("lede")}</p>
        <nav className={styles.row} aria-label="primary">
          <Link href="/sign-in">{t("cta")}</Link>
          <a href="https://vitruvio.sh/docs/concepts/what-is-a-boltzmann-brain">{t("docs")}</a>
        </nav>
        <nav className={styles.locales} aria-label={t("language")}>
          {routing.locales.map((candidate) => (
            <Link key={candidate} href="/" locale={candidate} aria-current={candidate === locale ? "true" : undefined}>
              {names(candidate)}
            </Link>
          ))}
        </nav>
      </div>
    </main>
  );
}
