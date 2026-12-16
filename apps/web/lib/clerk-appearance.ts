import type { ClerkProvider } from "@clerk/nextjs";
import type { ComponentProps } from "react";

type Appearance = NonNullable<ComponentProps<typeof ClerkProvider>["appearance"]>;

const EDGE = "#373a38"; // --border, --input (ash)
const EDGE_STRONG = "#4b4f4c"; // --border-strong (cinder)
const HOVER = "color-mix(in srgb, #bc2925 94%, #e7ebe4)"; // --primary-hover
const ACTIVE = "color-mix(in srgb, #bc2925 86%, #131313)"; // --primary-active

/** Clerk's components in the house palette. Colours are the measured values of `app/styles/tokens.css`, written
 * out because Clerk derives its shades from them; the faces are the app's own variables, which resolve where
 * Clerk renders. Cards sit flush: on the door they stand on the page, as the form does in the design. */
export const clerkAppearance = {
  variables: {
    colorPrimary: "#bc2925", // --primary (robe)
    colorPrimaryForeground: "#e7ebe4", // --primary-foreground (lit)
    colorBackground: "#191a19", // --popover (soot)
    colorForeground: "#e7ebe4", // --foreground (lit)
    colorInput: "#131313", // --background (pitch): a well in the soot
    colorInputForeground: "#e7ebe4",
    colorNeutral: "#acb2ac", // --foreground-veiled
    colorMuted: "#242625", // --muted (smoke)
    colorMutedForeground: "#8c928d", // --muted-foreground
    colorBorder: "#373a38", // --border (ash)
    colorRing: "#e52216", // --ring (vermilion)
    colorDanger: "#f4543e", // vermilion-lit
    colorSuccess: "#7d9177", // verdigris
    colorWarning: "#ae8554", // ochre
    colorShadow: "#000000",
    colorModalBackdrop: "rgba(8, 8, 8, 0.72)", // --overlay
    fontFamily: "var(--font-sans)",
    fontFamilyButtons: "var(--font-sans)",
    fontFamilyMono: "var(--font-mono)",
    fontSize: "0.9375rem",
    borderRadius: "4px", // --radius-md
  },
  options: {
    socialButtonsPlacement: "top",
    socialButtonsVariant: "blockButton",
    elevation: "flush",
  },
  // The controls as the design draws them (`.field input`, `.btn`, `.btn.primary`): a drawn edge and no lifted
  // shadow. Clerk sets its edge and shadows under `[data-variant]`, which outranks these classes: hence !important.
  elements: {
    formFieldLabel: { fontSize: "0.875rem", fontWeight: 500, color: "#acb2ac" },
    formFieldInput: {
      border: `1px solid ${EDGE} !important`, // --input
      boxShadow: "none !important",
      caretColor: "#e52216",
      "&:hover": { borderColor: `${EDGE_STRONG} !important` },
      "&:focus": { borderColor: "#e52216 !important", boxShadow: "0 0 0 3px rgba(229, 34, 22, 0.3) !important" }, // --ring, --ring-soft
    },
    formButtonPrimary: {
      border: "1px solid #bc2925 !important",
      boxShadow: "none !important",
      fontWeight: 500,
      "&::after": { display: "none" },
      "&:hover": { backgroundColor: `${HOVER} !important`, borderColor: `${HOVER} !important` },
      "&:active": { backgroundColor: `${ACTIVE} !important`, borderColor: `${ACTIVE} !important` },
    },
    socialButtonsBlockButton: {
      backgroundColor: "#242625", // --muted
      border: `1px solid ${EDGE_STRONG} !important`,
      boxShadow: "none !important",
      "&:hover": { backgroundColor: `${EDGE} !important`, borderColor: "#7f8681 !important" },
    },
    dividerLine: { backgroundColor: EDGE },
    dividerText: { color: "#8c928d" },
  },
} satisfies Appearance;

/** The sign-in and sign-up forms on the door (`.site.signin`): the form stands on the page itself and fills the
 * column the page gives it. On the first step the page says the title and links the other door in its own words,
 * so Clerk's link to the other form is not drawn; on a later step Clerk's header names the step, in the page's
 * display voice (the page's own title steps aside: see `pages-account.css`). */
export const doorAppearance = {
  variables: {
    colorBackground: "#131313", // --background (pitch): the page
    colorInput: "#191a19", // --card (soot), as the design's fields
  },
  elements: {
    rootBox: { width: "100%" },
    cardBox: { width: "100%", maxWidth: "100%" },
    header: { alignItems: "flex-start", textAlign: "start" },
    headerTitle: {
      fontFamily: "var(--font-display)",
      fontSize: "2.5rem",
      fontWeight: 800, // --display-weight
      fontStretch: "68%", // --display-stretch
      lineHeight: 1,
      letterSpacing: "-0.012em", // --display-track
      color: "#e7ebe4",
    },
    headerSubtitle: { fontSize: "0.9375rem", color: "#acb2ac" },
    // the door's controls are the large ones (`.btn.lg`, a field's full height)
    formFieldInput: { height: "2.625rem", maxHeight: "none" },
    formButtonPrimary: { height: "2.75rem", fontSize: "0.9375rem" },
    socialButtonsBlockButton: { height: "2.75rem" },
    footerAction__signIn: { display: "none" },
    footerAction__signUp: { display: "none" },
  },
} satisfies Appearance;
