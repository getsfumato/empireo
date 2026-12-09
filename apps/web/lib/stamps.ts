const STATES = ["authorized", "unsigned", "attributable", "unauthorized"] as const;

export const stateKey = (state: string) => ((STATES as readonly string[]).includes(state) ? (state as (typeof STATES)[number]) : "unknown");

/** One diagnostic sentence for the overview. A head the install has not judged yet keeps the registry's provisional
 * note on the end; an installed head, and a state of unknown, do not. */
export function overviewAuthenticityWhy(a: { state: string; installed: boolean }, sentence: string, indexVerdict: string): string {
  if (!a.installed && a.state !== "unknown") return `${sentence} · ${indexVerdict}`;
  return sentence;
}
