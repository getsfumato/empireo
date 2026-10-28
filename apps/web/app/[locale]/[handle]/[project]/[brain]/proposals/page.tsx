import { auth } from "@clerk/nextjs/server";
import { getFormatter, getTranslations, setRequestLocale } from "next-intl/server";

import { Chip } from "@/components/Chip";
import { NewProposalForm } from "@/components/NewProposalForm";
import { Runhead } from "@/components/Runhead";
import { Link } from "@/i18n/navigation";
import { apiFetch, short, type ProposalOut } from "@/lib/api";
import { getBrain } from "@/lib/brains";

export function stateKind(state: ProposalOut["state"]): "" | "ok" | "warn" | "bad" {
  if (state === "merged") return "ok";
  if (state === "planned") return "ok";
  if (state === "blocked" || state === "failed") return "bad";
  if (state === "closed") return "";
  return "warn";
}

export default async function ProposalsPage({ params }: PageProps<"/[locale]/[handle]/[project]/[brain]/proposals">) {
  const { locale, handle, project, brain } = await params;
  setRequestLocale(locale);
  const data = await getBrain(handle, project, brain);
  const { isAuthenticated } = await auth();
  const t = await getTranslations("Proposals");
  const format = await getFormatter();
  const base = `/${handle}/${project}/${brain}`;
  const apiPath = `/b/${handle}/${project}/${brain}`;
  const rows = await apiFetch<ProposalOut[]>(`${apiPath}/proposals`);
  const open = rows.filter((p) => !["merged", "closed"].includes(p.state));
  const done = rows.filter((p) => ["merged", "closed"].includes(p.state));

  const item = (p: ProposalOut) => (
    <div className="it" key={p.id}>
      <div>
        <Link href={`${base}/proposals/${p.number}`} className="lit">
          #{p.number} · {p.title}
        </Link>
        <div className="d">
          {p.opened_by ? <span className="handle">{p.opened_by}</span> : "—"} · <span className="mono">{p.source_repository}</span>:{p.source_tag} → {p.target_branch} ·{" "}
          {format.dateTime(new Date(p.created_at), { dateStyle: "medium" })}
          {p.plan_summary ? ` · ${Object.values(p.plan_summary.modules).reduce((n, m) => n + m.added_by_them, 0)} ${t("blocksOffered")}` : ""}
        </div>
      </div>
      <Chip kind={stateKind(p.state)}>{t(`state.${p.state}`)}</Chip>
    </div>
  );

  return (
    <main id="main" className="folio">
      <div className="margin">
        <Runhead head="PARADISO · V · MERCURIO" plate="flags" />
      </div>
      <div className="text">
        <div className="entry">
          <h1>{t("title")}</h1>
          <p className="read">{t("lede")}</p>
        </div>
        <div className="list">{open.length ? open.map(item) : <p className="muted">{t("noneOpen")}</p>}</div>
        {done.length ? (
          <div className="entry">
            <h2 className="sc">{t("finished")}</h2>
            <div className="list">{done.map(item)}</div>
          </div>
        ) : null}
        {isAuthenticated && data.head ? <NewProposalForm base={base} apiPath={apiPath} defaultBranch={data.head.branch ?? "main"} /> : null}
      </div>
      <aside className="gloss">
        <section>
          <h2 className="sc">{t("howTitle")}</h2>
          <p className="muted" style={{ fontSize: ".9rem" }}>
            {t("howBody")}
          </p>
          <p className="digest" style={{ marginTop: ".5rem", overflowWrap: "anywhere" }}>
            {short(data.head?.snapshot_digest ?? "", 16)}… · {data.head?.branch ?? data.brain.default_tag}
          </p>
        </section>
      </aside>
    </main>
  );
}
