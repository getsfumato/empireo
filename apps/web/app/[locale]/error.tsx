"use client";

import { useTranslations } from "next-intl";
import { useEffect } from "react";

import { LonePage } from "@/components/LonePage";

/** A page outside a brain that could not be read. `retry` re-fetches the segment. The message never includes a
 * stack or `error.digest`; a missing brain stays on the brain's own error boundary. */
export default function LocaleError({ error, retry }: { error: unknown; retry: () => void }) {
  const t = useTranslations("AppError");
  useEffect(() => {
    console.error(error);
  }, [error]);
  return <LonePage state="off" title={t("title")} body={t("body")} retryLabel={t("retry")} onRetry={() => retry()} projectsLabel={t("projects")} />;
}
