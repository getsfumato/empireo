import { auth } from "@clerk/nextjs/server";
import { cache } from "react";

import { redirect } from "@/i18n/navigation";
import { type Locale } from "@/i18n/routing";

import { apiFetch, type Me } from "./api";

/** The signed-in user as the API knows them, or null for a visitor. Cached per request, so a layout and its page
 * that both ask cost one call to /me. */
export const getMe = cache(async (): Promise<Me | null> => {
  const { isAuthenticated } = await auth();
  return isAuthenticated ? apiFetch<Me>("/me") : null;
});

/** The signed-in user as the API knows them; sends the visitor to sign-in otherwise, with the page they asked for
 * as the way back (Clerk reads it from the request; the proxy tells it where this locale's sign-in is). */
export async function requireUser(): Promise<Me> {
  const me = await getMe();
  if (!me) {
    const { redirectToSignIn } = await auth();
    return redirectToSignIn();
  }
  return me;
}

/** A user who has chosen a handle; sends the others through onboarding first. */
export async function requireOnboarded(locale: Locale): Promise<Me> {
  const me = await requireUser();
  if (!me.onboarded) redirect({ href: "/onboarding", locale });
  return me;
}
