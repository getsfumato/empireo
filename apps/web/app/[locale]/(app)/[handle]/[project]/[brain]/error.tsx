"use client";

import { useTranslations } from "next-intl";
import { useEffect } from "react";

import { Icon } from "@/components/Icon";
import { Plate } from "@/components/Plate";
import { Link } from "@/i18n/navigation";

/** A brain page that could not be read: the registry or the API refused or failed. It renders under the brain's
 * header and tabs, says so plainly, offers a retry, and never shows a stack. A missing brain is a 404 (notFound) and
 * never lands here. */
export default function BrainError({ error, retry }: { error: unknown; retry: () => void }) {
  const t = useTranslations("BrainError");
  const digest = error instanceof Error && "digest" in error && typeof error.digest === "string" ? error.digest : null;
  useEffect(() => {
    console.error(error);
  }, [error]);
  return (
    <main id="main" className="forge norail">
      <div className="content">
        <div className="lone inbrain">
          <Plate state="off" />
          <h2 className="title">{t("title")}</h2>
          <p className="read">{t("body")}</p>
          <div className="formrow">
            <button className="btn" type="button" onClick={() => retry()}>
              <Icon name="history" size={15} />
              <span>{t("retry")}</span>
            </button>
            <Link className="btn ghost" href="/projects">
              {t("projects")}
            </Link>
          </div>
          {digest ? (
            <p className="muted small">
              <span className="mono">{t("ref", { digest })}</span>
            </p>
          ) : null}
        </div>
      </div>
    </main>
  );
}
