"use client";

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
  const headers = new Headers(init.headers);
  if (init.body && !headers.has("content-type")) headers.set("content-type", "application/json");
  const response = await fetch(`/api${path}`, { ...init, headers, credentials: "same-origin" });
  if (!response.ok) {
    let detail: { code?: string; message?: string } = {};
    try {
      const body = await response.json();
      detail = typeof body?.detail === "object" && body.detail ? body.detail : { message: String(body?.detail ?? "") };
    } catch {
      /* no body */
    }
    throw new ClientApiError(response.status, detail.code ?? "error", detail.message ?? `HTTP ${response.status}`);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}
