import { esUY } from "@clerk/localizations/es-UY";
import type { ClerkProvider } from "@clerk/nextjs";
import type { ComponentProps } from "react";

type Localization = NonNullable<ComponentProps<typeof ClerkProvider>["localization"]>;

/** The door's own words for the first step of each form: Clerk draws them as its header, so the page needs no title
 * of its own and nothing reaches into Clerk's markup to hide one. */
export type DoorWords = { signIn: string; signInLede: string; signUp: string; signUpLede: string };

/** What Clerk's rioplatense catalog (es-UY, which already says "ingresá", "tenés") leaves in English. */
const ES_GAPS = {
  formFieldInputPlaceholder__signUpPassword: "Creá una contraseña",
  formFieldInputPlaceholder__username: "Ingresá tu nombre de usuario",
  formFieldInputPlaceholder__organizationDomain: "ejemplo.com",
  formFieldInput__emailAddress_format: "Formato de ejemplo: nombre@ejemplo.com",
  footerActionLink__alternativePhoneCodeProvider: "Mandame el código por SMS",
} satisfies Localization;

/** What es-UY says with "su" where the rest of it says "vos". */
const ES_VOS = {
  signIn: { start: { actionLink__use_passkey: "Usá una clave de acceso" } },
  signUp: { start: { actionLink__use_email: "Usá tu correo", actionLink__use_phone: "Usá tu teléfono" } },
} satisfies Localization;

/** Clerk's catalog for the locale with the door's words on top: Spanish in voseo, English as Clerk ships it. */
export function clerkLocalization(locale: string, words: DoorWords): Localization {
  const base: Localization = locale === "es" ? { ...esUY, ...ES_GAPS } : {};
  const vos: Localization = locale === "es" ? ES_VOS : {};
  return {
    ...base,
    signIn: { ...base.signIn, start: { ...base.signIn?.start, ...vos.signIn?.start, title: words.signIn, subtitle: words.signInLede } },
    signUp: { ...base.signUp, start: { ...base.signUp?.start, ...vos.signUp?.start, title: words.signUp, subtitle: words.signUpLede } },
  };
}
