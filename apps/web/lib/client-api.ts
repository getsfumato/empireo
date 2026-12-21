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

export async function clientApi<T>(path: string, init: RequestInit = {}): Promise<T> {
  if (!safeApiPath(path)) throw new ClientApiError(404, "not_found", "no such address");
  const headers = new Headers(init.headers);
  if (init.body && !headers.has("content-type")) headers.set("content-type", "application/json");
  // a call that hangs is given up, so a poll or a form never waits on it forever; it then reads as a network failure
  const signal = init.signal ? AbortSignal.any([init.signal, AbortSignal.timeout(REQUEST_TIMEOUT_MS)]) : AbortSignal.timeout(REQUEST_TIMEOUT_MS);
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
