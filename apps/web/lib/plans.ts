import catalogue from "./plans.json";

/** What a plan can limit, in the order it is told. */
export const LIMITS = ["private_brains", "storage_gb", "branches", "queries", "pages", "embedding_mtokens", "audio_minutes", "video_minutes", "ocr_pages"] as const;
export type LimitName = (typeof LIMITS)[number];
export type Limits = Partial<Record<LimitName, number | null>>;

export const PLAN_IDS = ["free", "registry", "runtime", "complete"] as const;
export type PlanId = (typeof PLAN_IDS)[number];
export const isPlan = (id: string | null): id is PlanId => (PLAN_IDS as readonly string[]).includes(id ?? "");

type Priced = { id: string; available: boolean; month: number; limits: Limits };

/** The catalogue, a copy of the API's plans.json: prices in USD, limits per month (docs/plans.md). */
export const CATALOGUE = catalogue as { currency: "USD"; plans: (Priced & { id: PlanId; year: number })[]; addons: (Priced & { id: "audio" | "media" })[]; over: Limits; dedicated_from: number };

/** The limits a plan has, in order, each with its amount; -1 stands for "no ceiling", which a message can choose on. */
export function told(limits: Limits): { name: LimitName; count: number }[] {
  return LIMITS.filter((name) => limits[name] !== undefined).map((name) => ({ name, count: limits[name] ?? -1 }));
}
