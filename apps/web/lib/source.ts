/** The same bound the content route uses before it stops inlining text (`INLINE_LIMIT` in the reader). */
export const INLINE_TEXT_BYTES = 512 * 1024;

export type SourceMode = "text" | "image" | "pdf" | "file";

/** What the block page can show. Markdown counts as text: it is drawn as characters, never as HTML. */
export function sourceMode(mediaType: string, size: number | null): SourceMode {
  if (mediaType.startsWith("image/")) return "image";
  if (mediaType === "application/pdf") return "pdf";
  const kind = mediaType.toLowerCase();
  if ((kind.startsWith("text/") || kind.includes("markdown")) && (size === null || size <= INLINE_TEXT_BYTES)) return "text";
  return "file";
}
