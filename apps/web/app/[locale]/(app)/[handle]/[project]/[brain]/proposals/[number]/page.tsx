import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Fragment } from "react";
import { getFormatter, getTranslations, setRequestLocale } from "next-intl/server";

import { stateKey } from "@/components/AuthenticityStamp";
import { Orbit } from "@/components/brand/Orbit";
import { authKind, Chip, proposalKind, verdictKind } from "@/components/Chip";
import { CopyCommand } from "@/components/CopyCommand";
import { Digest } from "@/components/Digest";
import { Icon } from "@/components/Icon";
import { ProposalActions } from "@/components/ProposalActions";
import { Stamp } from "@/components/Stamp";
import { Link } from "@/i18n/navigation";
import { brainApi } from "@/lib/api-path";
import { ApiError, apiFetch, MODULES, short, type ProposalDetail } from "@/lib/api";
import { describeFailure } from "@/lib/failures";

export async function generateMetadata({ params }: PageProps<"/[locale]/[handle]/[project]/[brain]/proposals/[number]">): Promise<Metadata> {
  const { number, locale } = await params;
  const t = await getTranslations({ locale, namespace: "Proposals" });
  return { title: t("numbered", { number }) };
}

/** A snapshot offered from another brain, judged block by block: its two verdicts, what it would change, the verdict
 * on each incoming block, what each merge strategy keeps, and the commands that merge it from the maintainer's CLI. */
export default async function ProposalPage({ params }: PageProps<"/[locale]/[handle]/[project]/[brain]/proposals/[number]">) {
  const { locale, handle, project, brain, number } = await params;
  setRequestLocale(locale);
  if (!/^\d+$/.test(number)) notFound();
  const t = await getTranslations("Proposals");
  const tb = await getTranslations("Brain");
  const te = await getTranslations("Errors");
  const format = await getFormatter();
  const base = `/${handle}/${project}/${brain}`;
  const apiPath = brainApi(handle, project, brain);
  let p: ProposalDetail;
  try {
    p = await apiFetch<ProposalDetail>(`${apiPath}/proposals/${number}`);
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) notFound();
    throw err;
  }
  const s = p.plan_summary;
  const offered = s?.offered;
  const signers = (offered?.signatures ?? []).map((x) => `${x.subject ?? x.key.slice(0, 19) + "…"}${x.claimed_scopes?.length ? ` (${x.claimed_scopes.join(", ")})` : ""}`);
  // the API decides who may re-plan or close (the opener and the target's writers), by the rule it enforces
  const canAct = p.can_act;
  const added = s ? Object.values(s.modules).reduce((n, m) => n + m.added_by_them, 0) : 0;
  // a failure the planner names is said in the reader's language; any other quotes what the API said, in its English
  const f = describeFailure("plan", p.error);
  const failure =
    f.kind === "known" ? (
      <>
        {f.namespace === "Errors" ? te(f.key as never, { message: "" } as never) : t(`failure.code.${f.key}` as never)}
        {f.quote ? (
          <>
            {" "}
            {t("failure.reason")} <span lang="en">{f.quote}</span>
          </>
        ) : null}
      </>
    ) : f.kind === "quoted" ? (
      <>
        {t("failure.reason")} <span lang="en">{f.message}</span>
      </>
    ) : (
      t("failure.unknown")
    );

  return (
    <main id="main" className="forge">
      <div className="content">
        <Link className="back" href={`${base}/proposals`}>
          <Icon name="left" size={14} />
          {t("title")}
        </Link>
        <header className="blockhead">
          <h2 className="title">
            <span className="muted">#{p.number}</span> {p.title}
          </h2>
          <p className="meta">
            <Chip kind={proposalKind(p.state)}>{t(`state.${p.state}`)}</Chip>
            <span>
              {p.opened_by ? <span className="handle">@{p.opened_by}</span> : "—"} <span className="muted">{t("from")}</span> <span className="mono wrap">{p.source_repository}</span>
            </span>
            <span className="mono">
              {p.source_tag} <Icon name="arrow" size={13} />
              <span className="sr">→</span> {p.target_branch}
            </span>
            <time className="muted" dateTime={p.created_at}>
              {format.dateTime(new Date(p.created_at), { dateStyle: "medium", timeStyle: "short" })}
            </time>
          </p>
        </header>
        {p.body ? (
          <section className="plain">
            <h2>{t("body")}</h2>
            <p className="read">{p.body}</p>
          </section>
        ) : null}
        <ProposalActions apiPath={apiPath} number={p.number} state={p.state} canAct={canAct} />
        {p.state === "planning" || p.state === "open" ? (
          <p className="installing" role="status">
            <Orbit size={26} label={t("planning")} />
            <span>{t("planning")}</span>
          </p>
        ) : p.state === "failed" ? (
          <div className="notice alert bad" role="status">
            <Icon name="x" />
            <b>{t("failedPlan")}</b>
            <p>{failure}</p>
          </div>
        ) : p.state === "merged" ? (
          <p className="notice">
            {t("mergedNote")} {p.merged_snapshot_digest ? <Digest value={p.merged_snapshot_digest} n={16} /> : "—"}
          </p>
        ) : null}
        {s && offered ? (
          <>
            <section className="headbar" aria-label={tb("verdicts")}>
              <div className="stamps">
                <Stamp
                  kind={offered.integrity === false ? "bad" : offered.integrity ? "ok" : ""}
                  label={tb("integrity")}
                  verdict={offered.integrity === false ? tb("integrityFailed") : offered.integrity ? tb("intact") : tb("unverified")}
                  why={offered.integrity ? t("intactOffered") : t("integrityOfferedWhy")}
                />
                <Stamp
                  kind={authKind(offered.state)}
                  label={tb("authenticity")}
                  verdict={tb(`state.${stateKey(offered.state ?? "unknown")}`)}
                  protocol={offered.state ?? "unknown"}
                  why={signers.length ? `${t("signedBy")}: ${signers.join(", ")} · ${t("stance")}` : `${t("unsignedOffered")}${offered.findings.length ? ` (${offered.findings.join(", ")})` : ""}`}
                />
              </div>
            </section>
            <section className="box" aria-labelledby="diff-h">
              <header>
                <b id="diff-h">{t("diff")}</b>
                <span className="muted">
                  {t("blocksOffered", { n: added })}
                </span>
              </header>
              <div className="scroll">
                <table className="tbl">
                  <thead>
                    <tr>
                      <th scope="col">{tb("module")}</th>
                      <th scope="col" className="num">
                        {t("addedByThem")}
                      </th>
                      <th scope="col" className="num">
                        {t("addedByUs")}
                      </th>
                      <th scope="col" className="num">
                        {t("removed")}
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {MODULES.map((m) => {
                      const row = s.modules[m];
                      return (
                        <tr key={m}>
                          <td className="t">
                            <i className={`sw ${m}`} aria-hidden="true" />
                            {m}
                          </td>
                          <td className="num">+{row?.added_by_them ?? 0}</td>
                          <td className="num">{row?.added_by_us ?? 0}</td>
                          <td className="num">{row?.removed ?? 0}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </section>
            <section className="box" aria-labelledby="verdicts-h">
              <header>
                <b id="verdicts-h">{t("verdicts")}</b>
                <span className="muted">
                  {tb("blocksN", { n: s.verdicts.length })}
                </span>
                <span className="muted push">
                  {Object.entries(s.verdict_counts).map(([k, v], i) => (
                    <Fragment key={k}>
                      {i ? " · " : ""}
                      <span lang="en">{k}</span> {v}
                    </Fragment>
                  ))}
                </span>
              </header>
              <div className="scroll">
                <table className="tbl">
                  <thead>
                    <tr>
                      <th scope="col">{t("block")}</th>
                      <th scope="col" className="c-kind">
                        {tb("module")}
                      </th>
                      <th scope="col" className="c-who">
                        {t("verdict")}
                      </th>
                      <th scope="col" className="c-subject">
                        {t("issue")}
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {s.verdicts.map((v) => {
                      const verdict = (
                        <Chip kind={verdictKind(v.status)} icon={v.status === "validated" ? "check" : v.status === "pending_review" ? "warn" : "x"}>
                          <span lang="en">{v.status}</span>
                        </Chip>
                      );
                      const issue = `${v.issues.join("; ")}${v.conflicts_with.length ? `${v.issues.length ? " · " : ""}${t("conflictsWith")} ${v.conflicts_with.map((c) => short(c)).join(", ")}` : ""}`;
                      return (
                        <tr key={v.block}>
                          <td className="t">
                            {v.title ?? <Digest value={v.block} n={16} />}
                            {v.title ? (
                              <span className="detail">
                                <Digest value={v.block} />
                              </span>
                            ) : null}
                            <span className="rowmeta">
                              {verdict}
                              <Chip>{v.memory_type}</Chip>
                              {issue ? <span>{issue}</span> : null}
                            </span>
                          </td>
                          <td className="c-kind">
                            <Chip>{v.memory_type}</Chip>
                          </td>
                          <td className="c-who">{verdict}</td>
                          <td className="c-subject muted">{issue}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </section>
            {s.attribution ? (
              <section className="box" aria-labelledby="strategy-h">
                <header>
                  <b id="strategy-h">{t("strategy")}</b>
                </header>
                <div className="scroll">
                  <table className="tbl">
                    <thead>
                      <tr>
                        <th scope="col">{t("strategyCol")}</th>
                        <th scope="col" className="num">
                          {t("parentsCol")}
                        </th>
                        <th scope="col">{t("snapshotsKept")}</th>
                        <th scope="col">{t("theirSig")}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {Object.values(s.attribution).map((st) => (
                        <tr key={st.strategy}>
                          <td className="t mono">{st.strategy}</td>
                          <td className="num">{st.parents}</td>
                          <td>
                            <Chip kind={st.keeps_their_snapshots ? "ok" : "warn"}>{st.keeps_their_snapshots ? t("yes") : t("no")}</Chip>
                          </td>
                          <td>
                            <Chip kind={st.their_signatures_survive ? "ok" : "warn"}>{st.their_signatures_survive ? t("yes") : t("no")}</Chip>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            ) : null}
            {p.state === "planned" || p.state === "blocked" ? (
              <section className="plain">
                <h2>{t("mergeCli")}</h2>
                <p className="muted">{t("mergeText")}</p>
                <CopyCommand command={p.merge_commands} pre what={t("mergeCommands")} />
              </section>
            ) : null}
          </>
        ) : null}
      </div>
      <aside className="rail">
        <section>
          <h2>{t("offered")}</h2>
          <dl>
            <dt>{tb("digest")}</dt>
            <dd>{p.source_snapshot_digest ? <Digest value={p.source_snapshot_digest} n={16} /> : "—"}</dd>
            <dt>{t("ancestor")}</dt>
            <dd>
              {p.ancestor_digest ? <Digest value={p.ancestor_digest} n={8} /> : "—"}
              {s ? (
                <>
                  <br />
                  <span className="muted small">{s.is_noop ? t("noop") : s.is_clean ? t("cleanWhy") : s.is_blocked ? t("blockedWhy") : t("conflictsWhy")}</span>
                </>
              ) : null}
            </dd>
            {s ? (
              <>
                <dt>{tb("blocks")}</dt>
                <dd className="mono">+{added}</dd>
                <dt>{t("snapshots")}</dt>
                <dd className="mono">{s.collapsed}</dd>
              </>
            ) : null}
            <dt>{t("stanceLabel")}</dt>
            <dd className="mono">offered</dd>
          </dl>
        </section>
        <section>
          <h2>{t("people")}</h2>
          <dl>
            <dt>{t("owner")}</dt>
            <dd>
              <span className="handle">@{handle}</span>
            </dd>
            <dt>{t("contributor")}</dt>
            <dd>{p.opened_by ? <span className="handle">@{p.opened_by}</span> : "—"}</dd>
          </dl>
        </section>
      </aside>
    </main>
  );
}
