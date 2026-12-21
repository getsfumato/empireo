import { REQUEST_TIMEOUT_MS, safeApiPath } from "./api-path";

/** Browser-side calls go to /api on the same origin; Next rewrites them to the API and the session cookie
 * travels along. The API verifies the token, so nothing is trusted from the client. */
export class ClientApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
  ) {
    super(message);
  }
}

/** `timeoutMs` bounds the call (REQUEST_TIMEOUT_MS by default); `null` lets it run as long as the API takes, for calls
 * that index a registry inline (link, sync). A call given up throws a DOMException named "TimeoutError". */
export async function clientApi<T>(path: string, { timeoutMs = REQUEST_TIMEOUT_MS, ...init }: RequestInit & { timeoutMs?: number | null } = {}): Promise<T> {
  if (!safeApiPath(path)) throw new ClientApiError(404, "not_found", "no such address");
  const headers = new Headers(init.headers);
  if (init.body && !headers.has("content-type")) headers.set("content-type", "application/json");
  const limit = timeoutMs === null ? null : AbortSignal.timeout(timeoutMs);
  const signal = init.signal && limit ? AbortSignal.any([init.signal, limit]) : (init.signal ?? limit ?? undefined);
  const response = await fetch(`/api${path}`, { ...init, headers, credentials: "same-origin", signal });
  if (!response.ok) {
    let detail: { code?: string; message?: string } = {};
    try {
      detail = errorDetail((await response.json())?.detail);
    } catch {
      /* no body */
    }
    throw new ClientApiError(response.status, detail.code ?? "error", detail.message || `HTTP ${response.status}`);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

/** The API's `detail`, whatever shape it came in: our own `{code, message}`, FastAPI's request validation (a list of
 * `{loc, msg}`, read as code "validation" and the messages joined), or a bare string. */
export function errorDetail(detail: unknown): { code?: string; message?: string } {
  if (Array.isArray(detail)) {
    const messages = detail.map((d) => (d && typeof d === "object" && "msg" in d ? String(d.msg) : String(d)));
    return { code: "validation", message: messages.join("; ") };
  }
  if (detail && typeof detail === "object") return detail as { code?: string; message?: string };
  return { message: detail == null ? "" : String(detail) };
}
