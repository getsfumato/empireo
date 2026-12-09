import { getTranslations } from "next-intl/server";

/** A failed install names the failure. Every other state is still waiting on the copy. */
export function notInstalledBody(state: string, noteFailed: string, noteBody: string): string {
  return state === "failed" ? noteFailed : noteBody;
}

/** The empty block a deep page shows while the head is not installed. Strings are already resolved so a test can
 * render it without booting Next. */
export function NotInstalledNoteView({ title, body }: { title: string; body: string }) {
  return (
    <div className="empty">
      <h2 className="sc">{title}</h2>
      <p className="read">{body}</p>
    </div>
  );
}

/** What a deep page shows while the head is not installed: the row under the tabs carries the live state. */
export async function NotInstalledNote({ state }: { state: string }) {
  const t = await getTranslations("Install");
  return <NotInstalledNoteView title={t("noteTitle")} body={notInstalledBody(state, t("noteFailed"), t("noteBody"))} />;
}
