import type { ClerkProvider } from "@clerk/nextjs";
import type { ComponentProps } from "react";

type Appearance = NonNullable<
  ComponentProps<typeof ClerkProvider>["appearance"]
>;

const EDGE = "var(--border)"; // --border, --input (ash)
const EDGE_STRONG = "var(--border-strong)"; // --border-strong (cinder)
const HOVER = "color-mix(in srgb, var(--primary) 94%, var(--foreground))"; // --primary-hover
const ACTIVE = "color-mix(in srgb, var(--primary) 86%, var(--background))"; // --primary-active
const LINK = {
  color: "var(--link)",
  fontWeight: 500,
  textDecoration: "underline",
  textDecorationColor: EDGE_STRONG,
  textUnderlineOffset: "3px",
  "&:hover": { color: "var(--link)", textDecorationColor: "var(--link)" },
};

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
    formFieldLabel: {
      fontSize: "0.875rem",
      fontWeight: 500,
      color: "var(--foreground-veiled)",
    },
    formFieldInput: {
      border: `1px solid ${EDGE} !important`, // --input
      boxShadow: "none !important",
      caretColor: "var(--ring)",
      "&:hover": { borderColor: `${EDGE_STRONG} !important` },
      "&:focus": {
        borderColor: "var(--ring) !important",
        boxShadow: "0 0 0 3px rgba(229, 34, 22, 0.3) !important",
      }, // --ring, --ring-soft
    },
    formButtonPrimary: {
      border: "1px solid var(--primary) !important",
      boxShadow: "none !important",
      fontWeight: 500,
      "&::after": { display: "none" },
      // the ring every other control draws (base.css :focus-visible): Clerk's own is the shadow removed above
      "&:focus-visible": { outline: "2px solid var(--ring)", outlineOffset: "2px" },
      "&:hover": {
        backgroundColor: `${HOVER} !important`,
        borderColor: `${HOVER} !important`,
      },
      "&:active": {
        backgroundColor: `${ACTIVE} !important`,
        borderColor: `${ACTIVE} !important`,
      },
    },
    socialButtonsBlockButton: {
      backgroundColor: "var(--muted)", // --muted
      border: `1px solid ${EDGE_STRONG} !important`,
      boxShadow: "none !important",
      "&:focus-visible": { outline: "2px solid var(--ring)", outlineOffset: "2px" },
      "&:hover": {
        backgroundColor: `${EDGE} !important`,
        borderColor: "var(--foreground-faint) !important",
      },
    },
    socialButtonsBlockButtonText: { color: "var(--foreground)" },
    // the code steps (sign-up's email code, a new device's code): each digit is a field like any other, so an empty
    // one is still drawn; Clerk's own edge for them is ash on soot and all but disappears
    otpCodeFieldInput: {
      border: `1px solid ${EDGE_STRONG} !important`,
      boxShadow: "none !important",
      caretColor: "var(--ring)",
      "&:focus": {
        borderColor: "var(--ring) !important",
        boxShadow: "0 0 0 3px rgba(229, 34, 22, 0.3) !important",
      }, // --ring, --ring-soft
    },
    // links are paper white with an underline, as everywhere else: red is for the primary action only
    footerActionLink: LINK,
    formFieldAction: LINK,
    identityPreviewEditButton: LINK,
    formResendCodeLink: {
      ...LINK,
      fontWeight: 400,
      "&:disabled": {
        color: "var(--muted-foreground)",
        textDecoration: "none",
      },
    },
    // Clerk's own window (the sign-in methods): the same rule for its links, and its photo and closing sections are
    // Empireo's pages, not a second place for the same thing
    profileSectionPrimaryButton: LINK,
    menuButton: LINK,
    navbarButton: { color: "var(--foreground-veiled)", '&[data-active="true"]': { color: "var(--foreground)" } },
    badge: { color: "var(--foreground-veiled)", backgroundColor: "transparent", border: `1px solid ${EDGE_STRONG}`, boxShadow: "none" },
    profileSection__profile: { display: "none" },
    profileSection__danger: { display: "none" },
    dividerLine: { backgroundColor: EDGE },
    dividerText: { color: "var(--muted-foreground)" },
  },
} satisfies Appearance;

/** The sign-in and sign-up forms on the door (`.site.signin`): the form stands on the page itself and fills the
 * column the page gives it. Clerk's header is the page's title, in the page's own words on the first step (see
 * `clerk-localization.ts`) and naming the step after it; the page links the other door itself, so Clerk's link to
 * the other form is not drawn. */
export const doorAppearance = {
  variables: {
    colorBackground: "var(--background)", // --background (pitch): the page
    colorInput: "var(--popover)", // --card (soot), as the design's fields
  },
  elements: {
    rootBox: { width: "100%" },
    cardBox: { width: "100%", maxWidth: "100%" },
    header: { alignItems: "flex-start", textAlign: "start" },
    headerTitle: {
      fontFamily: "var(--font-display)",
      fontSize: "1.875rem",
      fontWeight: 600, // --display-weight
      lineHeight: 1.15, // --display-leading
      letterSpacing: "-0.022em", // --display-track
      color: "var(--foreground)",
    },
    headerSubtitle: {
      fontSize: "0.9375rem",
      color: "var(--foreground-veiled)",
    },
    // the door's controls are the large ones (`.btn.lg`, a field's full height)
    formFieldInput: { height: "2.625rem", maxHeight: "none" },
    formButtonPrimary: { height: "2.75rem", fontSize: "0.9375rem" },
    socialButtonsBlockButton: { height: "2.75rem" },
    footerAction__signIn: { display: "none" },
    footerAction__signUp: { display: "none" },
  },
} satisfies Appearance;

/** The other door (sign-in ↔ sign-up) keeps where the reader was going, so someone sent here from a page comes back to
 * it whichever door they take. Only an address on this site is carried: a path, or a full URL on `host` (Clerk writes
 * the way back as one), which is carried as its path. */
export function withReturn(path: string, redirectUrl: string | string[] | undefined, host?: string | null): string {
  if (typeof redirectUrl !== "string") return path;
  let back = redirectUrl;
  if (/^https?:\/\//i.test(back)) {
    let url: URL;
    try {
      url = new URL(back);
    } catch {
      return path;
    }
    if (!host || url.host !== host) return path;
    back = url.pathname + url.search + url.hash;
  }
  // "//host" and "/\\host" both leave the site in a browser
  if (!/^\/(?![/\\])/.test(back)) return path;
  return `${path}?redirect_url=${encodeURIComponent(back)}`;
}

/** The host the reader's browser used, as Clerk sees it: behind a proxy that is x-forwarded-host (its first value),
 * else Host. withReturn compares Clerk's way back against it. */
export function publicHost(headers: Headers): string | null {
  return headers.get("x-forwarded-host")?.split(",")[0].trim() || headers.get("host");
}
