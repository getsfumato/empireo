/** The failure codes the API records on an install (apps/api: jobs.py, brains/reader/service.py, brains/clients.py)
 * and on a plan (proposals/planner.py, jobs.py). A code listed here has words in the reader's language; any other
 * code quotes the API's message in its own English. Keep these lists in step with the API. */
export const INSTALL_FAILURES = ["install_failed", "lock_expired", "token_key_missing", "host_not_allowed", "credentials_unavailable", "tag_moved", "too_large", "missing_layout"] as const;
export const PLAN_FAILURES = ["access_revoked", "no_target_head", "target_not_installed", "plan_failed", "lock_expired", "host_not_allowed", "token_key_missing", "credentials_unavailable"] as const;

/** Plan failures worded for a proposal (`Proposals.failure.code.*`); the rest of `PLAN_FAILURES` share `Errors.*`. */
export const PLAN_OWN = ["access_revoked", "no_target_head", "target_not_installed", "plan_failed", "lock_expired"] as const;

/** Failures whose API message carries the specific reason (a size limit, the install's own error): shown after the words. */
const QUOTED = new Set(["too_large", "target_not_installed"]);

export type Failure =
  | { kind: "known"; namespace: "Errors" | "Proposals.failure.code"; key: string; quote: string | null }
  | { kind: "quoted"; message: string }
  | { kind: "unknown" };

/** How to say a failure: by its code when we have words for it, else by quoting the API, else that no reason came. */
export function describeFailure(kind: "install" | "plan", error: { code?: unknown; message?: unknown } | null | undefined): Failure {
  const code = typeof error?.code === "string" ? error.code : "";
  const message = typeof error?.message === "string" ? error.message : "";
  const known: readonly string[] = kind === "install" ? INSTALL_FAILURES : PLAN_FAILURES;
  if (known.includes(code)) {
    const own = kind === "plan" && (PLAN_OWN as readonly string[]).includes(code);
    return { kind: "known", namespace: own ? "Proposals.failure.code" : "Errors", key: code, quote: QUOTED.has(code) && message ? message : null };
  }
  if (message) return { kind: "quoted", message };
  return { kind: "unknown" };
}
