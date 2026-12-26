import { isClerkAPIResponseError, isReverificationCancelledError } from "@clerk/nextjs/errors";

/** What Clerk says about a refused change, in its own words; null when the failure was not an answer of Clerk's. */
export function clerkMessage(err: unknown): string | null {
  if (!isClerkAPIResponseError(err)) return null;
  const first = err.errors[0];
  return first?.longMessage || first?.message || null;
}

/** The reader closed Clerk's "confirm it is you" window: they changed their mind, and nothing failed. */
export const cancelled = (err: unknown) => isReverificationCancelledError(err as Parameters<typeof isReverificationCancelledError>[0]);

/** Runs a change at Clerk that must have happened when it resolves. Without a connection Clerk's client swallows the
 * failure and resolves all the same, so being offline before or after it is the failure. */
export async function atClerk<T>(change: () => Promise<T>): Promise<T> {
  const connected = () => {
    if (!navigator.onLine) throw new TypeError("offline");
  };
  connected();
  const done = await change();
  connected();
  return done;
}
