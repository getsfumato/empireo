import { ClientApiError } from "./client-api";

const FIRST_MS = 2000;
const CAP_MS = 30_000;

/** How long to wait before the next read of something still running: two seconds, half as long again each time, never
 * more than thirty. */
export const pollDelay = (attempt: number) => Math.min(CAP_MS, Math.round(FIRST_MS * 1.5 ** attempt));

/** Whether a failed read is worth another try. The API's refusals (no session, no such thing) do not change by asking
 * again, except an expired token, which the browser renews by itself; a timeout, a rate limit, a failure on its side or a lost connection may. */
export function worthRetrying(err: unknown): boolean {
  if (!(err instanceof ClientApiError)) return true;
  if (err.status === 401) return err.code === "expired";
  return err.status >= 500 || err.status === 408 || err.status === 429;
}
