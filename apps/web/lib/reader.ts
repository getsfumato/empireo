import { ApiError, apiFetch, type BlockOut, type BlocksOut, type CatalogClassOut, type CatalogOut, type SearchOut } from "./api";

/** A deep read fails with 409 until the head is installed; pages render the install row instead of crashing. */
export class NotInstalled extends Error {
  constructor(public state: string) {
    super("not installed");
  }
}

async function deep<T>(fn: () => Promise<T>): Promise<T> {
  try {
    return await fn();
  } catch (err) {
    if (err instanceof ApiError && err.status === 409) {
      const body = err.body as { detail?: { code?: string; state?: string } } | null;
      if (body?.detail?.code === "not_installed") throw new NotInstalled(body.detail.state ?? "absent");
    }
    throw err;
  }
}

export const getBlocks = (path: string, type: string, offset: number, limit: number, contains: string) =>
  deep(() => apiFetch<BlocksOut>(`${path}/modules/${type}/blocks?limit=${limit}&offset=${offset}${contains ? `&contains=${encodeURIComponent(contains)}` : ""}`));

export const getBlock = (path: string, id: string) => deep(() => apiFetch<BlockOut>(`${path}/blocks/${id}`));

export const getCatalog = (path: string) => deep(() => apiFetch<CatalogOut>(`${path}/catalog`));

export const getCatalogClass = (path: string, reference: string) => deep(() => apiFetch<CatalogClassOut>(`${path}/catalog/class?reference=${encodeURIComponent(reference)}`));

export const search = (path: string, text: string, limit = 20) =>
  deep(() => apiFetch<SearchOut>(`${path}/search`, { method: "POST", body: JSON.stringify({ text, limit, include: ["media"] }) }));
