import { auth } from "@clerk/nextjs/server";

/** Server-side calls to the empireo API, authenticated with the session token Clerk minted for this request. */
const ORIGIN = process.env.EMPIREO_API_ORIGIN ?? "http://localhost:8000";

export class ApiError extends Error {
  constructor(
    public status: number,
    public body: unknown,
  ) {
    super(`api ${status}`);
  }
}

export type Me = {
  id: string;
  clerk_user_id: string;
  handle: string | null;
  email: string | null;
  display_name: string | null;
  avatar_url: string | null;
  github_login: string | null;
  onboarded: boolean;
  created_at: string;
};

export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const { getToken } = await auth();
  const token = await getToken();
  const headers = new Headers(init.headers);
  if (token) headers.set("authorization", `Bearer ${token}`);
  if (init.body && !headers.has("content-type")) headers.set("content-type", "application/json");
  const response = await fetch(`${ORIGIN}/api${path}`, { ...init, headers, cache: "no-store" });
  if (!response.ok) {
    let body: unknown = null;
    try {
      body = await response.json();
    } catch {
      body = await response.text().catch(() => null);
    }
    throw new ApiError(response.status, body);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}
