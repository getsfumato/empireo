import { esUY } from "@clerk/localizations/es-UY";
import type { ClerkProvider } from "@clerk/nextjs";
import type { ComponentProps } from "react";

type Localization = NonNullable<
  ComponentProps<typeof ClerkProvider>["localization"]
>;

/** The door's own words for the first step of each form: Clerk draws them as its header, so the page needs no title
 * of its own and nothing reaches into Clerk's markup to hide one. */
export type DoorWords = {
  signIn: string;
  signInLede: string;
  signUp: string;
  signUpLede: string;
};

/** What Clerk's rioplatense catalog (es-UY, which already says "ingresá", "tenés") leaves in English. */
const ES_GAPS = {
  formFieldInputPlaceholder__signUpPassword: "Creá una contraseña",
  formFieldInputPlaceholder__username: "Ingresá tu nombre de usuario",
  formFieldInputPlaceholder__organizationDomain: "ejemplo.com",
  formFieldInput__emailAddress_format: "Formato de ejemplo: nombre@ejemplo.com",
  footerActionLink__alternativePhoneCodeProvider: "Mandame el código por SMS",
} satisfies Localization;

const PROTECT = {
  title: "Verificando tu pedido",
  subtitle: "Esperá un momento mientras verificamos tu pedido.",
  loading: "Cargando…",
  retryButton: "Probá de nuevo",
};

/** What es-UY says with "su" where the rest of it says "vos", and the later steps it leaves in English. */
const ES_STEPS = {
  signIn: {
    start: { actionLink__use_passkey: "Usá una clave de acceso" },
    protectCheck: PROTECT,
    passkeyMfa: {
      title: "Usá tu clave de acceso",
      subtitle:
        "Con tu clave de acceso confirmás que sos vos. Tu dispositivo puede pedirte la huella, la cara o el bloqueo de pantalla.",
    },
    passwordCompromised: { title: "Contraseña comprometida" },
    passwordUntrusted: { title: "Contraseña no confiable" },
    emailLink: {
      verifiedTransferable: {
        title: "Correo verificado",
        subtitle: "Volvé a la pestaña original para seguir",
      },
    },
  },
  signUp: {
    start: {
      actionLink__use_email: "Usá tu correo",
      actionLink__use_phone: "Usá tu teléfono",
    },
    protectCheck: PROTECT,
  },
} satisfies Localization;

type Tree = { [key: string]: unknown };
const isTree = (v: unknown): v is Tree =>
  typeof v === "object" && v !== null && !Array.isArray(v);

/** Layer catalogs: later ones win key by key, at any depth. */
function layer(...catalogs: Tree[]): Tree {
  const out: Tree = {};
  for (const catalog of catalogs)
    for (const [k, v] of Object.entries(catalog))
      out[k] = isTree(v) && isTree(out[k]) ? layer(out[k], v) : v;
  return out;
}

/** Clerk's catalog for the locale with the door's words on top: Spanish in voseo, English as Clerk ships it. */
export function clerkLocalization(
  locale: string,
  words: DoorWords,
): Localization {
  const spanish = locale === "es" ? [esUY as Tree, ES_GAPS, ES_STEPS] : [];
  const door = {
    signIn: { start: { title: words.signIn, subtitle: words.signInLede } },
    signUp: { start: { title: words.signUp, subtitle: words.signUpLede } },
  };
  return layer(...spanish, door) as Localization;
}
