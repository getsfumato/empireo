import { auth } from "@clerk/nextjs/server";

import { redirect } from "@/i18n/navigation";
import { type Locale } from "@/i18n/routing";

import { apiFetch, type Me } from "./api";

/** The signed-in user as the API knows them; sends the visitor to sign-in otherwise. */
export async function requireUser(locale: Locale): Promise<Me> {
  const { isAuthenticated } = await auth();
  if (!isAuthenticated) redirect({ href: "/sign-in", locale });
  return apiFetch<Me>("/me");
}

/** A user who has chosen a handle; sends the others through onboarding first. */
export async function requireOnboarded(locale: Locale): Promise<Me> {
  const me = await requireUser(locale);
  if (!me.onboarded) redirect({ href: "/onboarding", locale });
  return me;
}
