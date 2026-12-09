/** The same bound the content route uses before it stops inlining text (`INLINE_LIMIT` in the reader). */
export const INLINE_TEXT_BYTES = 512 * 1024;

/** A blob id the content route accepts. Anything else must not be interpolated into a URL. */
const BLOB_DIGEST = /^sha256:[0-9a-f]{64}$/;

export function isBlobDigest(value: string): boolean {
  return BLOB_DIGEST.test(value);
}

export type SourceMode = "text" | "image" | "pdf" | "file";

const RASTER = new Set(["image/png", "image/jpeg", "image/gif", "image/webp", "image/avif"]);

/** What the block page can show. Markdown counts as text: it is drawn as characters, never as HTML. */
export function sourceMode(mediaType: string, size: number | null): SourceMode {
  const kind = mediaType.toLowerCase();
  if (RASTER.has(kind)) return "image";
  if (kind === "application/pdf") return "pdf";
  if ((kind.startsWith("text/") || kind.includes("markdown")) && (size === null || size <= INLINE_TEXT_BYTES)) return "text";
  return "file";
}
