import { ApiError, apiFetch, apiFetchText, type BlockOut, type BlocksOut, type CatalogClassOut, type CatalogOut, type CatalogSourcesOut, type SearchOut } from "./api";
import { notFound } from "next/navigation";

import { INLINE_TEXT_BYTES } from "./source";

/** A deep read fails with 409 until the head is installed; pages render the install row instead of crashing. A 404 that
 * names a missing address (no such tag, module, block or brain) is the 404 page; a bare 404 without a code (content
 * that could not be read) stays a read that failed. A brain relinked mid-read answers 409, not not_found. */
export class NotInstalled extends Error {
  constructor(public state: string) {
    super("not installed");
  }
}

/** Search is not offered here: this Empireo runs no search service, or the brain lives in another registry. A service
 * that exists and is down says whether to retry, and stays a read that failed. */
export class SearchUnavailable extends Error {
  constructor() {
    super("search unavailable");
  }
}

/** The API's codes for an address with nothing behind it. */
const MISSING = new Set(["no_head", "no_module", "block_not_found", "not_found", "no_class"]);

function detailCode(body: unknown): string | undefined {
  const detail = (body as { detail?: unknown } | null)?.detail;
  return detail && typeof detail === "object" && "code" in detail ? String((detail as { code: unknown }).code) : undefined;
}

async function deep<T>(fn: () => Promise<T>): Promise<T> {
  try {
    return await fn();
  } catch (err) {
    if (err instanceof ApiError && err.status === 409) {
      const body = err.body as { detail?: { code?: string; state?: string } } | null;
      if (body?.detail?.code === "not_installed") throw new NotInstalled(body.detail.state ?? "absent");
    }
    if (err instanceof ApiError && err.status === 404 && MISSING.has(detailCode(err.body) ?? "")) notFound();
    throw err;
  }
}

export const getBlocks = (path: string, type: string, offset: number, limit: number, contains: string, tag?: string) =>
  deep(() => apiFetch<BlocksOut>(`${path}/modules/${type}/blocks?limit=${limit}&offset=${offset}&tag=${encodeURIComponent(tag ?? "")}${contains ? `&contains=${encodeURIComponent(contains)}` : ""}`));

export const getBlock = (path: string, id: string, tag?: string) => deep(() => apiFetch<BlockOut>(`${path}/blocks/${encodeURIComponent(id)}${tag ? "?tag=" + encodeURIComponent(tag) : ""}`));

/** The blob as text, or null when it should stay a download: over the cap, or any failed fetch. */
export async function readSourceText(path: string, size: number | null): Promise<string | null> {
  if (size !== null && size > INLINE_TEXT_BYTES) return null;
  try {
    return await apiFetchText(path, INLINE_TEXT_BYTES);
  } catch {
    return null;
  }
}

export const getCatalog = (path: string, tag?: string) => deep(() => apiFetch<CatalogOut>(`${path}/catalog${tag ? "?tag=" + encodeURIComponent(tag) : ""}`));

export const getCatalogClass = (path: string, reference: string, tag?: string) => deep(() => apiFetch<CatalogClassOut>(`${path}/catalog/class?reference=${encodeURIComponent(reference)}${tag ? "&tag=" + encodeURIComponent(tag) : ""}`));

export const CATALOG_PAGE = 80;

export const getCatalogSources = (
  path: string,
  reference: string | null,
  offset: number,
  limit: number,
  membership: "direct" | "effective" | "unclassified" = "effective",
  tag?: string,
) =>
  deep(() =>
    apiFetch<CatalogSourcesOut>(
      `${path}/catalog/sources?membership=${membership}&limit=${limit}&offset=${offset}${reference ? `&reference=${encodeURIComponent(reference)}` : ""}${tag ? `&tag=${encodeURIComponent(tag)}` : ""}`,
    ),
  );

export async function search(path: string, text: string, limit = 20, tag?: string): Promise<SearchOut> {
  try {
    return await deep(() => apiFetch<SearchOut>(`${path}/search${tag ? "?tag=" + encodeURIComponent(tag) : ""}`, { method: "POST", body: JSON.stringify({ text, limit, include: ["media"] }) }));
  } catch (err) {
    if (err instanceof ApiError && err.status === 503 && detailCode(err.body) === "RUNTIME_UNAVAILABLE") {
      const { detail } = err.body as { detail: object };
      if (!("retryable" in detail)) throw new SearchUnavailable();
    }
    throw err;
  }
}
