"use client";

import { useClerk, useReverification } from "@clerk/nextjs";
import { useLocale, useTranslations } from "next-intl";

import { cancelled, clerkMessage } from "@/lib/clerk-errors";
import { ClientApiError, clientApi } from "@/lib/client-api";

import { TypedConfirm } from "./TypedConfirm";
import { useApiError } from "./useApiError";

/** What Clerk's hook reads as "ask who it is, then try again". */
const ASK_AGAIN = { clerk_error: { type: "forbidden", reason: "reverification-error", metadata: { reverification: { level: "multi_factor", afterMinutes: 10 } } } } as const;

/** Closing the account: what goes with it, the handle typed to show it is meant, and a recent sign-in, which the API
 * demands and Clerk's window asks for. */
export function CloseAccount({ handle, projects, brains }: { handle: string; projects: number; brains: number }) {
  const t = useTranslations("CloseAccount");
  const locale = useLocale();
  const clerk = useClerk();
  const apiError = useApiError();

  const close = useReverification(async () => {
    try {
      await clientApi<void>("/me", { method: "DELETE", body: JSON.stringify({ handle }) });
      return null;
    } catch (err) {
      if (err instanceof ClientApiError && err.code === "reverification_required") return ASK_AGAIN;
      throw err;
    }
  });

  async function closeIt() {
    // Clerk's hook asks once; refused a second time, it hands back the refusal instead of throwing it
    if (await close()) throw new ClientApiError(403, "reverification_required", "sign in again");
    // the session names nobody now: leave with a full load, whatever Clerk says to a sign-out it cannot place
    await clerk.signOut().catch(() => {});
    // eslint-disable-next-line @next/next/no-location-assign-relative-destination -- a client navigation would keep pages read as this person
    window.location.assign(`/${locale}`);
  }

  return (
    <TypedConfirm
      word={handle}
      losses={[t("losesProjects", { projects, brains }), t("losesKeys"), t("losesHandle", { handle }), t("keeps")]}
      open={t("open")}
      type={t.rich("type", { handle: () => <code>{handle}</code> })}
      confirm={t("confirm")}
      busyLabel={t("closing")}
      onConfirm={closeIt}
      explain={(err) => {
        const said = clerkMessage(err);
        return cancelled(err) ? t("notConfirmed") : said ? t("refused", { message: said }) : apiError(err);
      }}
    />
  );
}
