/** Pure formatting helpers, safe in client components: this module imports nothing from the server. */

export const MODULES = ["canonical", "episodic", "semantic", "procedural", "provenance"] as const;

export function short(digest: string, n = 12): string {
  const hex = digest.startsWith("sha256:") ? digest.slice(7) : digest;
  return hex.slice(0, n);
}

/** The history route rejects an offset above this. A larger search param is an empty page, not an error folio. */
export const HISTORY_OFFSET_MAX = 100_000;

/** A history `offset` search param: a safe non-negative integer, `"past"` when it exceeds the route's cap, else 0.
 * Any such integer is a real window. The next page starts after the rows just loaded, so a non-aligned offset does not skip. */
export function historyOffset(given: string | undefined): number | "past" {
  if (given === undefined || given === "") return 0;
  if (!/^\d+$/.test(given)) return 0;
  const value = Number(given);
  if (!Number.isSafeInteger(value)) return 0;
  if (value > HISTORY_OFFSET_MAX) return "past";
  return value;
}

/** A path inside a brain, kept at the tag being read: every internal link goes through here, so following a citation
 * or a module from a branch never drops the reader back onto the default tag. Empty values are left out. */
export function atTag(path: string, tag?: string, query: Record<string, string | number | undefined> = {}): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) if (value !== undefined && value !== "") params.set(key, String(value));
  if (tag) params.set("tag", tag);
  return params.size ? path + "?" + params.toString() : path;
}

/** A history page URL. Offset 0 is the bare path, which is the head of the chain. */
export function historyHref(base: string, offset: number, tag?: string): string {
  const params = new URLSearchParams();
  if (offset > 0) params.set("offset", String(offset));
  if (tag) params.set("tag", tag);
  return params.size ? base + "?" + params.toString() : base;
}

/** The history page that holds this snapshot, at its row. */
export function snapshotHref(base: string, digest: string, tag?: string): string {
  const params = new URLSearchParams({ at: digest });
  if (tag) params.set("tag", tag);
  return `${base}?${params}#${snapshotAnchor(digest)}`;
}

const UNITS = ["B", "KB", "MB", "GB", "TB"];

/** A size in the reader's own way of writing numbers. Whole up to KB, one decimal after that. */
export function kb(size: number | null | undefined, locale = "en"): string {
  if (!size) return "—";
  const digits = (unit: number) => (unit < 2 ? 0 : 1);
  let unit = 0;
  // the next unit as soon as this one would read 1024
  while (unit < UNITS.length - 1 && Number((size / 1024 ** unit).toFixed(digits(unit))) >= 1024) unit++;
  const shown = new Intl.NumberFormat(locale, { minimumFractionDigits: digits(unit), maximumFractionDigits: digits(unit) }).format(size / 1024 ** unit);
  return `${shown} ${UNITS[unit]}`;
}

const MONTH = /^(\d{4})-(0[1-9]|1[0-2])$/;

/** The month before or after one written YYYY-MM. */
export function monthBeside(month: string, step: 1 | -1): string {
  const [, year, number] = MONTH.exec(month) ?? [];
  return new Date(Date.UTC(Number(year), Number(number) - 1 + step, 1)).toISOString().slice(0, 7);
}

export const isMonth = (value: unknown): value is string => typeof value === "string" && MONTH.test(value) && value >= "2000";

/** A readable title for a block payload: the label, title, name or statement it carries, else its id. */
export function payloadTitle(payload: Record<string, unknown>, fallback: string): string {
  for (const key of ["label", "title", "name", "statement", "summary", "text"]) {
    const v = payload[key];
    if (typeof v === "string" && v.trim()) return v.length > 160 ? v.slice(0, 157) + "…" : v;
  }
  return fallback;
}

/** A name for where a source came from: the file at the end of a path or address, else the address without its scheme,
 * else the sentence the origin is. */
export function originName(origin: string): string {
  const cut = (text: string) => (text.length > 120 ? text.slice(0, 117) + "…" : text);
  const uri = /^[a-z][a-z0-9+.-]*:\/\/(.+)$/i.exec(origin);
  const path = uri ? uri[1].replace(/[?#].*$/, "") : /^(?:\/|\.{1,2}\/|~\/|[a-z]:\\)/i.test(origin) ? origin : null;
  if (path === null) return cut(origin);
  const segments = path.split(/[\\/]/).filter(Boolean);
  const last = segments.at(-1) ?? "";
  // an address names its resource by the whole path unless it ends in a file ("…/1778764/native-v1" is not a name)
  if (uri && !(segments.length > 1 && /\.[a-z0-9]{1,8}$/i.test(last))) return cut(segments.join("/") || origin);
  return cut(last || origin);
}

/** What a canonical source is called: its own title, else its origin's name, else null. The runtime fills an untitled
 * row's title with its media type or its id, and neither names anything. */
export function sourceName(row: { block_id: string; title?: string | null; origin?: string | null; media_type?: string | null }): string | null {
  const title = row.title?.trim();
  if (title && title !== row.media_type && title !== row.block_id) return title;
  const origin = row.origin?.trim();
  return origin ? originName(origin) : null;
}

/** The history anchor of a snapshot: the history page gives each entry this id, the overview links to it. */
export const snapshotAnchor = (digest: string) => `s-${digest.replace(/^sha256:/, "").slice(0, 12)}`;

/** Effective source count for a class, from the tree counts or a legacy embedded list. */
export function classSourceCount(item: {
  effective_source_count?: number;
  source_count?: number;
  sources?: unknown[];
  direct_source_count?: number;
  direct_sources?: unknown[];
}): number {
  return item.effective_source_count ?? item.source_count ?? item.sources?.length ?? item.direct_source_count ?? item.direct_sources?.length ?? 0;
}

/** A price of ours, in US dollars and saying so: "$" alone is another currency for many readers. */
export function usd(amount: number, locale: string): string {
  const digits = Number.isInteger(amount) ? 0 : 2;
  return `US$ ${new Intl.NumberFormat(locale, { minimumFractionDigits: digits, maximumFractionDigits: 3 }).format(amount)}`;
}
