import { revalidatePath } from "next/cache";
import { notFound } from "next/navigation";
import { getFormatter, getTranslations, setRequestLocale } from "next-intl/server";

import { Link } from "@/i18n/navigation";
import type { Locale } from "@/i18n/routing";
import { ApiError, apiFetch, type PlanSummary } from "@/lib/api";
import { requireOnboarded } from "@/lib/session";

type Review = {
  code: string;
  repository: string;
  tag: string;
  base_digest: string;
  draft_digest: string;
  snapshot: string;
  expires_at: string;
  status: "pending" | "stale" | "expired" | "rejected" | "publishing" | "approved" | "failed";
  confirmation: "passkey" | "ssh";
};

const inbox = "/signing-requests";

export default async function SigningPage({ params, searchParams }: PageProps<"/[locale]/settings/signing">) {
  const { locale } = await params;
  setRequestLocale(locale);
  await requireOnboarded(locale as Locale);
  const t = await getTranslations("Signing");
  const format = await getFormatter();
  const { code, offset } = await searchParams;
  if (!code) {
    const start = typeof offset === "string" && /^\d{1,9}$/.test(offset) ? Number(offset) : 0;
    const rows = await apiFetch<Review[]>(inbox + "?offset=" + start);
    return (
      <>
        <header className="pagehead"><h1>{t("title")}</h1></header>
        {rows.length === 0 && <p>{t("empty")}</p>}
        <ul className="rows">
          {rows.map((row) => (
            <li key={row.code}>
              <Link className="rtitle" href={{ pathname: "/settings/signing", query: { code: row.code } }}>
                {row.repository}:{row.tag}
              </Link>
              <p>{t(row.status)} · <code>{row.code}</code></p>
            </li>
          ))}
        </ul>
        {start > 0 && <Link href={"/settings/signing?offset=" + Math.max(0, start - 50)}>{t("previous")}</Link>}
        {rows.length === 50 && <Link href={"/settings/signing?offset=" + (start + 50)}>{t("next")}</Link>}
      </>
    );
  }
  if (typeof code !== "string" || !/^[0-9A-F]{16}$/.test(code)) notFound();
  const path = inbox + "/" + code;
  const review = await apiFetch<Review & { summary: PlanSummary }>(path + "/plan").catch((error) => {
    if (error instanceof ApiError && error.status === 404) notFound();
    throw error;
  });
  const plan = review.summary;
  async function reject() {
    "use server";
    await requireOnboarded(locale as Locale);
    try {
      await apiFetch(path + "/reject", { method: "POST" });
    } catch (error) {
      if (!(error instanceof ApiError && error.status === 409)) throw error;
    }
    revalidatePath("/[locale]/settings/signing", "page");
  }
  return (
    <>
      <Link href="/settings/signing">{t("title")}</Link>
      <header className="pagehead"><h1>{review.repository}:{review.tag}</h1></header>
      <p>{t(review.status)} · <code>{code}</code></p>
      <p>{t("expires")} {format.dateTime(new Date(review.expires_at), { dateStyle: "medium", timeStyle: "short" })}</p>
      <p>{t(review.confirmation === "ssh" ? "ssh" : "confirmation")}</p>
      <dl>
        {([["base", review.base_digest], ["draft", review.draft_digest], ["snapshot", review.snapshot]] as const).map(([label, digest]) => (
          <div key={label}><dt>{t(label)}</dt><dd><code style={{ overflowWrap: "anywhere" }}>{digest}</code></dd></div>
        ))}
      </dl>
      <h2>{t("changes")}</h2>
      <p>{t(plan.is_blocked ? "blocked" : plan.is_clean ? "clean" : "conflicts")}</p>
      <ul>
        {Object.entries(plan.modules).map(([name, counts]) => (
          <li key={name}>{name} · +{counts.added_by_them} / −{counts.removed}</li>
        ))}
      </ul>
      {(["excluded", "withdrawn", "cascaded", "untransferred"] as const).map((effect) => {
        const value = plan[effect];
        if (!value || (typeof value === "object" && Object.keys(value).length === 0)) return null;
        return (
          <details key={effect}>
            <summary>{t(effect)}</summary>
            <pre style={{ overflowX: "auto" }}>{JSON.stringify(value, null, 2)}</pre>
          </details>
        );
      })}
      {plan.verdicts.map((v) => (
        <details key={v.block}>
          <summary>{v.memory_type} · {v.title || v.block} · {v.status}</summary>
          <pre style={{ overflowX: "auto" }}>{JSON.stringify(v, null, 2)}</pre>
        </details>
      ))}
      <details>
        <summary>{t("verification")}</summary>
        <pre style={{ overflowX: "auto" }}>{JSON.stringify(plan.offered, null, 2)}</pre>
      </details>
      {review.status === "pending" && <form action={reject}><button type="submit" className="btn">{t("reject")}</button></form>}
    </>
  );
}
