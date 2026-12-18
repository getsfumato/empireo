import { Icon } from "./Icon";

export function Chip({ kind = "", icon, children }: { kind?: "" | "ok" | "warn" | "bad" | "mono"; icon?: string; children: React.ReactNode }) {
  return (
    <span className={`chip ${kind}`.trim()}>
      {icon ? <Icon name={icon} size={13} /> : null}
      {children}
    </span>
  );
}

/** The chip kind for an authenticity state: verdigris for authorized, ochre for the unsigned and attributable, red for
 * unauthorized and anything worse. "unknown" is not a verdict and takes no verdict colour. */
export function authKind(state: string | null | undefined): "" | "ok" | "warn" | "bad" {
  if (state === "authorized") return "ok";
  if (state === "unsigned" || state === "attributable") return "warn";
  if (!state || state === "unknown") return "";
  return "bad";
}
