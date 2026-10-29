/** Pure formatting helpers, safe in client components: this module imports nothing from the server. */

export const MODULES = ["canonical", "episodic", "semantic", "procedural", "provenance"] as const;

export function short(digest: string, n = 12): string {
  const hex = digest.startsWith("sha256:") ? digest.slice(7) : digest;
  return hex.slice(0, n);
}

export function kb(size: number | null | undefined): string {
  if (!size) return "—";
  if (size < 1024) return `${size} B`;
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(0)} KB`;
  return `${(size / 1024 / 1024).toFixed(1)} MB`;
}

/** A readable title for a block payload: the label, title, name or statement it carries, else its id. */
export function payloadTitle(payload: Record<string, unknown>, fallback: string): string {
  for (const key of ["label", "title", "name", "statement", "summary", "text"]) {
    const v = payload[key];
    if (typeof v === "string" && v.trim()) return v.length > 160 ? v.slice(0, 157) + "…" : v;
  }
  return fallback;
}

/** The history anchor of a snapshot: the history page gives each entry this id, the overview links to it. */
export const snapshotAnchor = (digest: string) => `s-${digest.replace(/^sha256:/, "").slice(0, 12)}`;
