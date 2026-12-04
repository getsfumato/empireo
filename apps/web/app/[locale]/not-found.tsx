"use client";

import { useTranslations } from "next-intl";

import { NoticeFolio } from "@/components/NoticeFolio";
import { useRouter } from "@/i18n/navigation";

/** A missing project, brain, or other address under this locale. Rendered inside the locale layout, so it is not
 * Next's default 404. Retry asks the router to read the address again. */
export default function LocaleNotFound() {
  const t = useTranslations("NotFound");
  const router = useRouter();
  return (
    <NoticeFolio
      runningHead={t("runningHead")}
      title={t("title")}
      body={t("body")}
      retryLabel={t("retry")}
      onRetry={() => router.refresh()}
      projectsLabel={t("projects")}
    />
  );
}
