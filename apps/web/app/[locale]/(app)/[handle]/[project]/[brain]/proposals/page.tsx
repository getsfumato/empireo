import type { Metadata } from "next";
import { auth } from "@clerk/nextjs/server";
import { getFormatter, getTranslations, setRequestLocale } from "next-intl/server";

import { Chip, proposalKind } from "@/components/Chip";
import { Digest } from "@/components/Digest";
import { Icon } from "@/components/Icon";
import { NewProposalForm } from "@/components/NewProposalForm";
import { Plate } from "@/components/Plate";
import { Link } from "@/i18n/navigation";
import { brainApi } from "@/lib/api-path";
import { apiFetch, type ProposalOut } from "@/lib/api";
import { getBrain } from "@/lib/brains";

export async function generateMetadata({ params }: PageProps<"/[locale]/[handle]/[project]/[brain]/proposals">): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "Brain.tabs" });
  return { title: t("proposals") };
}

export default async function ProposalsPage({ params }: PageProps<"/[locale]/[handle]/[project]/[brain]/proposals">) {
  const { locale, handle, project, brain } = await params;
  setRequestLocale(locale);
  const data = await getBrain(handle, project, brain);
  const { isAuthenticated } = await auth();
  const t = await getTranslations("Proposals");
  const tb = await getTranslations("Brain");
  const format = await getFormatter();
  const base = `/${handle}/${project}/${brain}`;
  const apiPath = brainApi(handle, project, brain);
  const rows = await apiFetch<ProposalOut[]>(`${apiPath}/proposals`);
  const open = rows.filter((p) => !["merged", "closed"].includes(p.state));
  const done = rows.filter((p) => ["merged", "closed"].includes(p.state));

  const item = (p: ProposalOut) => (
    <li key={p.id}>
      <div className="rhead">
        <Chip kind={proposalKind(p.state)}>{t(`state.${p.state}`)}</Chip>
      </div>
      <Link className="rtitle" href={`${base}/proposals/${p.number}`}>
        <span className="muted">#{p.number}</span> {p.title}
      </Link>
      <div className="rmeta">
        {p.opened_by ? <span className="handle">@{p.opened_by}</span> : null}
        <span className="mono wrap">
          {p.source_repository}:{p.source_tag} <Icon name="arrow" size={13} />
          <span className="sr">→</span> {p.target_branch}
        </span>
        {p.plan_summary ? (
          <span>
            {t("blocksOffered", { n: Object.values(p.plan_summary.modules).reduce((n, m) => n + m.added_by_them, 0) })}
          </span>
        ) : null}
        <time dateTime={p.created_at}>{format.dateTime(new Date(p.created_at), { dateStyle: "medium" })}</time>
      </div>
    </li>
  );

  return (
    <main id="main" className="forge">
      <div className="content">
        <header className="pagehead">
          <div>
            <h2 className="title">{t("title")}</h2>
            <p className="read">{t("lede")}</p>
          </div>
        </header>
        {open.length ? (
          <ul className="results rise">{open.map(item)}</ul>
        ) : (
          <div className="emptyrow">
            <Plate state="void" />
            <p>{t("noneOpen")}</p>
          </div>
        )}
        {done.length ? (
          <section className="plain">
            <h2>{t("finished")}</h2>
            <ul className="results">{done.map(item)}</ul>
          </section>
        ) : null}
        {isAuthenticated && data.head ? <NewProposalForm base={base} apiPath={apiPath} defaultBranch={data.head.branch ?? "main"} /> : null}
      </div>
      <aside className="rail">
        <section>
          <h2>{t("howTitle")}</h2>
          <p className="muted small">{t("howBody")}</p>
          {data.head ? (
            <dl>
              <dt>{t("branch")}</dt>
              <dd className="mono">{data.head.branch ?? data.brain.default_tag}</dd>
              <dt>{tb("headMarker")}</dt>
              <dd>
                <Digest value={data.head.snapshot_digest} bold />
              </dd>
            </dl>
          ) : null}
        </section>
      </aside>
    </main>
  );
}
