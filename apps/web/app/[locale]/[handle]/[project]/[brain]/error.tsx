"use client";

import { useTranslations } from "next-intl";
import { useEffect } from "react";

import { PlateMark } from "@/components/PlateMark";
import { Link } from "@/i18n/navigation";

/** A brain page that could not be read: the registry or the API refused or failed. Says so plainly, offers a
 * retry, and never shows a stack. A missing brain is a 404 (notFound) and never lands here. */
export default function BrainError({ error, retry }: { error: unknown; retry: () => void }) {
  const t = useTranslations("BrainError");
  const motif = useTranslations("Motif");
  const digest = error instanceof Error && "digest" in error && typeof error.digest === "string" ? error.digest : null;
  useEffect(() => {
    console.error(error);
  }, [error]);
  return (
    <main id="main" className="folio two">
      <div className="margin">
        <PlateMark plate="folio" label={motif("folio")} />
        <div className="runhead">
          <b>STIGIA</b>
        </div>
      </div>
      <div className="text">
        <div className="entry">
          <h1>{t("title")}</h1>
          <p className="read">{t("body")}</p>
          {digest ? <p className="muted mono">{t("ref", { digest })}</p> : null}
        </div>
        <div className="line">
          <button className="btn" type="button" onClick={() => retry()}>
            {t("retry")}
          </button>
          <Link href="/projects">{t("projects")}</Link>
        </div>
      </div>
    </main>
  );
}
