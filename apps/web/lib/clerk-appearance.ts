/** Clerk's components in the house palette (DESIGN.md). Values are the measured tokens, not variables: Clerk
 * renders inside its own stylesheet and resolves these on its side. */
export const clerkAppearance = {
  variables: {
    colorPrimary: "#bc2925",
    colorPrimaryForeground: "#e7ebe4",
    colorBackground: "#191a19",
    colorForeground: "#e7ebe4",
    colorInput: "#131313",
    colorInputForeground: "#e7ebe4",
    colorNeutral: "#acb2ac",
    colorMuted: "#242625",
    colorMutedForeground: "#8c928d",
    colorBorder: "#373a38",
    colorRing: "#e52216",
    colorDanger: "#f4543e",
    colorSuccess: "#7d9177",
    colorWarning: "#ae8554",
    colorShadow: "#000000",
    colorModalBackdrop: "rgba(19, 19, 19, 0.7)",
    fontFamily: "var(--ui)",
    fontFamilyButtons: "var(--ui)",
    fontFamilyMono: "var(--mono)",
    fontSize: "0.95rem",
    borderRadius: "4px",
  },
  options: {
    socialButtonsPlacement: "top",
    socialButtonsVariant: "blockButton",
    elevation: "flush",
  },
} as const;
