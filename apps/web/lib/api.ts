import "server-only";

import { auth } from "@clerk/nextjs/server";

import { REQUEST_TIMEOUT_MS, safeApiPath } from "./api-path";
import type { Limits } from "./plans";

export { classSourceCount, kb, MODULES, originName, payloadTitle, short, sourceName } from "./format";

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

async function apiRequest(path: string, init: RequestInit = {}): Promise<Response> {
  const { getToken } = await auth();
  const token = await getToken();
  const headers = new Headers(init.headers);
  if (token) headers.set("authorization", `Bearer ${token}`);
  if (init.body && !headers.has("content-type")) headers.set("content-type", "application/json");
  // a segment that decodes to "." or ".." (or hides a slash) would reach another endpoint with this user's session
  if (!safeApiPath(path)) throw new ApiError(404, { detail: { code: "not_found", message: "no such address" } });
  const signal = init.signal ? AbortSignal.any([init.signal, AbortSignal.timeout(REQUEST_TIMEOUT_MS)]) : AbortSignal.timeout(REQUEST_TIMEOUT_MS);
  return fetch(`${ORIGIN}/api${path}`, { ...init, headers, cache: "no-store", signal });
}

async function apiError(response: Response): Promise<ApiError> {
  let body: unknown = null;
  try {
    body = await response.json();
  } catch {
    body = await response.text().catch(() => null);
  }
  return new ApiError(response.status, body);
}

export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await apiRequest(path, init);
  if (!response.ok) throw await apiError(response);
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

/** A content body as text, or null when it is larger than `limit` bytes. The body is not buffered past that. */
export async function apiFetchText(path: string, limit: number): Promise<string | null> {
  const response = await apiRequest(path);
  if (!response.ok) throw await apiError(response);
  const declared = response.headers.get("content-length");
  const disposition = (response.headers.get("content-disposition") ?? "").toLowerCase();
  if ((declared !== null && Number(declared) > limit) || disposition.startsWith("attachment")) {
    await response.body?.cancel();
    return null;
  }
  const reader = response.body?.getReader();
  if (!reader) {
    const text = await response.text();
    return new TextEncoder().encode(text).byteLength > limit ? null : text;
  }
  const chunks: Uint8Array[] = [];
  let total = 0;
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    total += value.byteLength;
    if (total > limit) {
      await reader.cancel();
      return null;
    }
    chunks.push(value);
  }
  const bytes = new Uint8Array(total);
  let offset = 0;
  for (const chunk of chunks) {
    bytes.set(chunk, offset);
    offset += chunk.byteLength;
  }
  return new TextDecoder().decode(bytes);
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
  signers: { fingerprint: string; outcome: string; scopes: string[]; in_trust_root: boolean }[];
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
  external_can_push?: boolean;
  last_synced_at?: string | null;
  sync_error_code?: string | null;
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
  actors?: ({ id: string; kind?: string } | string)[] | null;
  assisted_by?: ({ id: string; kind?: string } | string)[] | null;
  integrity?: boolean | null;
  authorized?: boolean | null;
  head?: boolean | null;
};

export type SignatureOut = {
  passkey_confirmed?: boolean;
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
  install?: InstallOut | null;
  /** What the owner's plan says about pushing here; only for who can push to a brain hosted by Empireo. */
  holding?: { branches: number; branch_limit: number | null; storage_full: boolean } | null;
  /** Who would read the scanned pages of drafts, and whether the owner agreed; null when nobody can. */
  ocr?: { recipient: string; enabled: boolean } | null;
};



// ---------------------------------------------------------------------------------------------- phase 5

export type InstallOut = {
  state: "absent" | "planned" | "installing" | "ready" | "failed" | "evicted";
  manifest_digest: string;
  tag?: string | null;
  snapshot_digest?: string | null;
  fetch_bytes?: number | null;
  disk_bytes?: number | null;
  block_count?: number | null;
  integrity?: boolean | null;
  roots?: Record<string, string> | null;
  verified_at?: string | null;
  authenticity?: {
    state?: string;
    required_scopes?: string[];
    signatures?: { key: string; subject?: string | null; claimed_scopes?: string[]; held_scopes?: string[]; outcome?: string }[];
    attribution?: { verified?: string[]; asserted?: string[]; legacy?: string[] };
    quorum_required?: number | null;
    quorum_met?: boolean | null;
    findings?: { key?: string | null; kind: string; detail?: string; blocking?: boolean }[];
  } | null;
  attribution?: Record<string, unknown> | null;
  error?: { code?: string; message?: string } | null;
};

export type BlockRow = {
  block_id: string;
  memory_type: string;
  title: string | null;
  detail: string | null;
  resolvable: boolean;
  origin: string | null;
  kind: string | null;
  media_type?: string | null;
  size?: number | null;
  blob?: string | null;
  authorship?: { claims?: { actor?: { id: string; kind: string }; actor_verified?: boolean; assisted_by?: { id: string }[] }[] } | null;
};

export type BlocksOut = {
  memory_type: string;
  root: string;
  block_count: number;
  matched: number;
  offset: number;
  limit: number;
  rows: BlockRow[];
  truncated: boolean;
};

export type ProvenanceRecord = {
  block_id: string;
  record: {
    record_type: string;
    block?: string;
    derived_from?: string[];
    actor?: { id: string; kind: string };
    assisted_by?: { id: string; kind?: string }[];
    at?: string;
    task?: string;
    verdict?: string;
    checks?: string[];
    origin?: string | null;
  };
};

export type BlockOut = {
  block: { block_id: string; memory_type: string; schema_version: number; payload: Record<string, unknown> };
  related: { block: string; records: ProvenanceRecord[]; count: number; truncated?: boolean };
};

export type CatalogClass = { reference: string; class_id: string; scheme: string; label: string; broader?: string[]; narrower?: string[]; direct_source_count?: number; effective_source_count?: number; direct_sources?: string[]; sources?: string[]; source_count?: number; direct_count?: number; children?: CatalogClass[] };
export type CatalogOut = { schema?: number; schemes: { name: string; classes: CatalogClass[] }[]; unclassified?: (string | { block_id?: string; title?: string })[]; unclassified_count?: number; source_count?: number };
export type CatalogClassOut = { classes: string[]; sources: string[]; source_rows: BlockRow[] };
export type CatalogSourcesOut = { reference: string | null; class_id: string | null; membership: "direct" | "effective" | "unclassified"; rows: BlockRow[]; matched: number; offset: number; limit: number; truncated: boolean };

export type SearchMedia = {
  block_id: string;
  blob: string;
  media_type: string;
  fragment: string;
  locator: string | null;
};

export type SearchMatch = {
  span?: { start: number; end: number; excerpt: string };
  media?: SearchMedia[];
  block_id: string;
  memory_type: string;
  content?: Record<string, unknown>;
  score?: string | number;
  sources?: { block_id: string; locator?: string }[];
  verified?: boolean;
  resolvable?: boolean;
  superseded_by?: string | null;
};
export type SearchOut = { matches: SearchMatch[]; all_verified: boolean; verified_against?: Record<string, string>; truncated?: boolean };



// ---------------------------------------------------------------------------------------------- phase 7

export type Verdict = { block: string; memory_type: string; status: string; issues: string[]; conflicts_with: string[]; missing_evidence: Record<string, unknown>; title: string | null };
export type Strategy = { strategy: string; parents: number; snapshots_written: number; keeps_their_snapshots: boolean; mints_new_identities: boolean; their_signatures_survive: boolean };
export type PlanSummary = {
  excluded?: unknown;
  withdrawn?: unknown;
  cascaded?: unknown;
  untransferred?: unknown;
  ancestor: string | null;
  theirs: string | null;
  is_noop: boolean;
  is_clean: boolean;
  is_blocked: boolean;
  collapsed: number;
  replayable: number;
  modules: Record<string, { added_by_them: number; added_by_us: number; removed: number; incoming: number; adopted: boolean }>;
  verdict_counts: Record<string, number>;
  verdicts: Verdict[];
  attribution: Record<string, Strategy> | null;
  offered: { state: string | null; integrity: boolean | null; required_scopes: string[] | null; findings: string[]; signatures: { key: string; subject: string | null; claimed_scopes: string[] | null; outcome: string | null }[]; trust_root: string | null };
};
export type SubscriptionOut = {
  plan: string;
  /** Polar's own word: active, trialing, past_due, paused… */
  status: string;
  /** it can be cancelled, or resumed */
  charging: boolean;
  cancel_at_period_end: boolean;
  period_end: string | null;
  /** it ended, and nothing more will be charged */
  over: boolean;
  /** storage over the plan is charged with it */
  metered?: boolean;
};

export type BillingOut = {
  enabled: boolean;
  plan: string | null;
  source: string | null;
  /** the plan's, by name; null has no ceiling */
  limits?: Limits;
  /** What the account holds now, whatever month is read. An API from before it was counted leaves it out. */
  held?: {
    storage: number;
    storage_limit: number | null;
    pays_over: boolean;
    /** Dollars per GB-month past the limit; null while it is not charged. */
    over_price?: number | null;
    private_brains: number;
    private_brains_limit: number | null;
    brains: { project: string; brain: string; bytes: number; branches: number }[];
  };
  subscription: SubscriptionOut | null;
  /** the plans one can subscribe to */
  offers: string[];
  /** Of those, the ones that can be paid by the year too. */
  yearly?: string[];
  month: string;
  since: string | null;
  meters: { name: string; unit: string; quantity: number; billable: number; limit: number | null }[];
  brains: { project: string | null; brain: string | null; egress: number; queries: number }[];
};

export type ProposalOut = {
  id: string;
  number: number;
  title: string;
  body: string | null;
  state: "open" | "planning" | "planned" | "blocked" | "merged" | "closed" | "failed";
  target_branch: string;
  source_repository: string;
  source_tag: string;
  source_snapshot_digest: string | null;
  target_head_digest_at_plan: string | null;
  ancestor_digest: string | null;
  plan_summary: PlanSummary | null;
  error: { code?: string; message?: string } | null;
  opened_by: string | null;
  created_at: string;
  planned_at: string | null;
  closed_at: string | null;
  merged_snapshot_digest: string | null;
};
/** `can_act`: whether the caller may re-plan or close it, as the API decides. */
export type ProposalDetail = ProposalOut & { merge_commands: string; can_act: boolean };
