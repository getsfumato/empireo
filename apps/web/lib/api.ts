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

// ---------------------------------------------------------------------------------------------- phase 4

export type HeadOut = {
  tag: string;
  branch: string | null;
  manifest_digest: string;
  snapshot_digest: string;
  protocol_version: number | null;
  trust_root_digest: string | null;
  module_summary: Record<string, { block_count?: number; size?: number; root?: string | null; embedding_model?: string | null; index_size?: number }>;
  history_count: number | null;
  authenticity: string;
  signers: { fingerprint: string; outcome: string; scopes: string[]; in_trust_root: boolean; user_id: string | null }[];
  resolved_at: string;
};

export type BrainSummary = {
  id: string;
  slug: string;
  description: string | null;
  visibility: "public" | "private";
  provider: string;
  repository: string;
  default_tag: string;
  created_at: string;
  head: HeadOut | null;
};

export type ProjectOut = {
  id: string;
  owner: string;
  slug: string;
  name: string;
  description: string | null;
  created_at: string;
  role: "owner" | "maintainer" | "reader" | null;
  brains: BrainSummary[];
};

export type SnapshotOut = {
  digest: string;
  parents: string[];
  created_at: string | null;
  labels: Record<string, string> | null;
  trust_root_digest: string | null;
  block_count: number;
  modules: Record<string, { block_count?: number; root?: string; embedding_model?: string | null; tombstones?: number }>;
  authenticity: string;
  source: string;
};

export type SignatureOut = {
  referrer_digest: string;
  snapshot_digest: string;
  key_fingerprint: string;
  scopes: string[];
  outcome: string | null;
  handle: string | null;
  seen_at: string;
};

export type TrustKeyOut = {
  fingerprint: string;
  public_key: string;
  subject: string | null;
  scopes: string[];
  since: number;
  retired_from: number | null;
  compromised_from: string | null;
  active: boolean;
  handle: string | null;
};

export type BrainOut = {
  brain: BrainSummary;
  owner: string;
  project: string;
  role: ProjectOut["role"];
  head: HeadOut | null;
  snapshot: SnapshotOut | null;
  signatures: SignatureOut[];
  trust_root: TrustKeyOut[];
  tags: HeadOut[];
  pull_reference: string;
};

export const MODULES = ["canonical", "episodic", "semantic", "procedural", "provenance"] as const;

export function short(digest: string, n = 12): string {
  const hex = digest.startsWith("sha256:") ? digest.slice(7) : digest;
  return hex.slice(0, n);
}
