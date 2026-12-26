import { isClerkAPIResponseError, isReverificationCancelledError } from "@clerk/nextjs/errors";

/** What Clerk says about a refused change, in its own words; null when the failure was not an answer of Clerk's. */
export function clerkMessage(err: unknown): string | null {
  if (!isClerkAPIResponseError(err)) return null;
  const first = err.errors[0];
  return first?.longMessage || first?.message || null;
}

/** The reader closed Clerk's "confirm it is you" window: they changed their mind, and nothing failed. */
export const cancelled = (err: unknown) => isReverificationCancelledError(err as Parameters<typeof isReverificationCancelledError>[0]);
