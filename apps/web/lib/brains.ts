import { notFound } from "next/navigation";
import { cache } from "react";

import { brainApi, projectApi } from "./api-path";
import { ApiError, apiFetch, type BrainOut, type ProjectOut, type SnapshotOut } from "./api";

const brainCached = cache(async (owner: string, project: string, brain: string, tag: string): Promise<BrainOut> => {
  try {
    return await apiFetch<BrainOut>(`${brainApi(owner, project, brain)}${tag ? `?tag=${encodeURIComponent(tag)}` : ""}`);
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) notFound();
    throw err;
  }
});

/** One API call per request for the brain a layout and its page both need. A 404 from the API is a 404 here. The tag
 * is normalised so `getBrain(o, p, b)` and `getBrain(o, p, b, undefined)` share the cached call. */
export const getBrain = (owner: string, project: string, brain: string, tag?: string) => brainCached(owner, project, brain, tag ?? "");

/** One project per request, keyed like getBrain. */
export const getProject = (owner: string, project: string) => projectCached(owner, project);

const projectCached = cache(async (owner: string, project: string): Promise<ProjectOut> => {
  try {
    return await apiFetch<ProjectOut>(projectApi(owner, project));
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) notFound();
    throw err;
  }
});

/** A brain's history; an unknown tag is a 404 here, like an unknown brain, rather than a read that failed. */
export const getHistory = cache(async (owner: string, project: string, brain: string, limit = 100, offset = 0, tag?: string): Promise<SnapshotOut[]> => {
  try {
    return await apiFetch<SnapshotOut[]>(`${brainApi(owner, project, brain)}/history?limit=${limit}&offset=${offset}${tag ? "&tag=" + encodeURIComponent(tag) : ""}`);
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) notFound();
    throw err;
  }
});

/** The row of the history a snapshot is on, or null when the history does not hold it. */
export async function getHistoryPlace(owner: string, project: string, brain: string, digest: string, tag?: string): Promise<number | null> {
  try {
    return (await apiFetch<{ offset: number }>(`${brainApi(owner, project, brain)}/history/${encodeURIComponent(digest)}/place${tag ? "?tag=" + encodeURIComponent(tag) : ""}`)).offset;
  } catch (err) {
    if (err instanceof ApiError && (err.status === 404 || err.status === 422)) return null;
    throw err;
  }
}

export const canWrite = (role: ProjectOut["role"]) => role === "owner" || role === "maintainer";

/** Who a signature or key reads as: the empireo handle when a registered key matches, else the subject it claims. */
export function signerName(data: BrainOut, fingerprint: string, subject?: string | null): string {
  const key = data.trust_root.find((k) => k.fingerprint === fingerprint);
  return key?.handle ? `@${key.handle}` : (subject ?? key?.subject ?? fingerprint.slice(0, 19) + "…");
}

/** The head's authenticity, from the one source every page reads: the installed brain's own judgement when the install
 * is ready, else the registry index's. Two pages that disagree about the same head is the bug this exists to prevent. */
export function authenticityOf(data: BrainOut) {
  const install = data.install ?? null;
  const deep = install?.state === "ready" && install.authenticity?.state ? install.authenticity : null;
  const state = deep?.state ?? data.head?.authenticity ?? "unknown";
  const signers = deep
    ? (deep.signatures ?? []).map((s) => {
        const scopes = (s.claimed_scopes ?? []).join(", ");
        const who = signerName(data, s.key, s.subject);
        return scopes ? `${who} (${scopes})` : who;
      })
    : (data.head?.signers ?? []).map((s) => `${signerName(data, s.fingerprint)}${s.scopes.length ? ` (${s.scopes.join(", ")})` : ""}`);
  const earlier = data.signatures.filter((s) => s.snapshot_digest !== data.head?.snapshot_digest);
  const signedElsewhere = new Set(earlier.map((s) => s.snapshot_digest)).size;
  // the most recently seen signature over another snapshot: where "an earlier snapshot carries a signature" points
  const lastSigned = earlier.reduce<(typeof earlier)[number] | null>((m, s) => (!m || s.seen_at > m.seen_at ? s : m), null)?.snapshot_digest ?? null;
  return {
    state,
    installed: deep !== null,
    signers,
    required: deep?.required_scopes ?? [],
    signedElsewhere,
    lastSigned,
    unvouched: (deep?.findings ?? []).some((f) => f.kind === "attribution_unverified"),
  };
}

/** The integrity seal, chosen on its own. Authenticity never feeds it: a ready intact install, a ready install that
 * failed to recompute, or anything not yet installed. */
export function integrityOf(install: { state: string; integrity?: boolean | null } | null | undefined): {
  status: "intact" | "failed" | "unverified";
  kind: "ok" | "bad" | "";
} {
  // not judged yet is not a warning: neutral, like an authenticity of unknown
  if (install?.state !== "ready") return { status: "unverified", kind: "" };
  if (install.integrity) return { status: "intact", kind: "ok" };
  return { status: "failed", kind: "bad" };
}
