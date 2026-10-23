import { getTranslations } from "next-intl/server";

/** What a deep page shows while the head is not installed: the row under the tabs carries the live state. */
export async function NotInstalledNote({ state }: { state: string }) {
  const t = await getTranslations("Install");
  return (
    <div className="empty">
      <h2 className="sc">{t("noteTitle")}</h2>
      <p className="read">{state === "failed" ? t("noteFailed") : t("noteBody")}</p>
    </div>
  );
}
