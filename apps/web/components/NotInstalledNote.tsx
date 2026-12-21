import { auth } from "@clerk/nextjs/server";
import { getTranslations } from "next-intl/server";

import { Icon } from "./Icon";

/** A failed install names the failure. Every other state is still waiting on the copy. When nothing is installing and the
 * reader has no session, nothing will start it: they are told so instead of being promised a page that never updates.
 * An install already running (someone else started it) does update the page, signed in or not. */
export function notInstalledBody(state: string, noteFailed: string, noteBody: string, noteSignedOut?: string): string {
  if (state === "failed") return noteFailed;
  if (noteSignedOut && (state === "absent" || state === "evicted")) return noteSignedOut;
  return noteBody;
}

/** The empty block a deep page shows while the head is not installed. Strings are already resolved so a test can
 * render it without booting Next. */
export function NotInstalledNoteView({ title, body, failed = false }: { title: string; body: string; failed?: boolean }) {
  return (
    <div className={failed ? "notice alert bad" : "notice alert"} role="status">
      <Icon name={failed ? "x" : "download"} />
      <b>{title}</b>
      <p>{body}</p>
    </div>
  );
}

/** What a deep page shows while the head is not installed: the row under the tabs carries the live state. */
export async function NotInstalledNote({ state }: { state: string }) {
  const [t, { isAuthenticated }] = await Promise.all([getTranslations("Install"), auth()]);
  const body = notInstalledBody(state, t("noteFailed"), t("noteBody"), isAuthenticated ? undefined : t("noteSignedOut"));
  return <NotInstalledNoteView title={t("noteTitle")} body={body} failed={state === "failed"} />;
}
