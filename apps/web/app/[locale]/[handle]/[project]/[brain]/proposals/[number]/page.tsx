import { auth } from "@clerk/nextjs/server";
import { notFound } from "next/navigation";
import { getFormatter, getTranslations, setRequestLocale } from "next-intl/server";

import { stateKey } from "@/components/AuthenticityStamp";
import { authKind, Chip } from "@/components/Chip";
import { CopyCommand } from "@/components/CopyCommand";
import { Icon } from "@/components/Icon";
import { ProposalActions } from "@/components/ProposalActions";
import { Runhead } from "@/components/Runhead";
import { Stamp } from "@/components/Stamp";
import { Link } from "@/i18n/navigation";
import { ApiError, apiFetch, MODULES, short, type ProposalDetail } from "@/lib/api";
import { canWrite, getBrain } from "@/lib/brains";
import { stateKind } from "@/lib/proposals";

const VERDICT_KIND: Record<string, "" | "ok" | "warn" | "bad"> = { validated: "ok", contradicted: "bad", pending_review: "warn", rejected: "bad" };

export default async function ProposalPage({ params }: PageProps<"/[locale]/[handle]/[project]/[brain]/proposals/[number]">) {
  const { locale, handle, project, brain, number } = await params;
  setRequestLocale(locale);
  if (!/^\d+$/.test(number)) notFound();
  const data = await getBrain(handle, project, brain);
  const { userId } = await auth();
  const t = await getTranslations("Proposals");
  const tb = await getTranslations("Brain");
  const format = await getFormatter();
  const base = `/${handle}/${project}/${brain}`;
  const apiPath = `/b/${handle}/${project}/${brain}`;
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
  const canAct = Boolean(userId) && (canWrite(data.role) || Boolean(p.opened_by));
  const added = s ? Object.values(s.modules).reduce((n, m) => n + m.added_by_them, 0) : 0;

  return (
    <main id="main" className="folio">
      <div className="margin">
        <Runhead head="PARADISO · V · MERCURIO" plate="flags" />
        <div className="marginal">
          <Link href={`${base}/proposals`}>
            <Icon name="chev" /> {t("title")}
          </Link>
        </div>
      </div>
      <div className="text">
        <div className="entry">
          <div className="titleline">
            <h1>
              #{p.number} · {p.title}
            </h1>
            <Chip kind={stateKind(p.state)}>{t(`state.${p.state}`)}</Chip>
          </div>
          <p className="meta">
            <span>
              {p.opened_by ? <span className="handle">{p.opened_by}</span> : "—"} {t("from")} <span className="mono">{p.source_repository}</span>
            </span>
            <span>
              <span className="mono">{p.source_tag}</span> → <span className="mono">{p.target_branch}</span>
            </span>
            <span className="muted">{format.dateTime(new Date(p.created_at), { dateStyle: "medium", timeStyle: "short" })}</span>
          </p>
          {p.body ? <p className="read">{p.body}</p> : null}
          <ProposalActions apiPath={apiPath} number={p.number} state={p.state} canAct={canAct} />
        </div>
        {p.state === "planning" || p.state === "open" ? (
          <div className="notice">{t("planning")}</div>
        ) : p.state === "failed" ? (
          <div className="notice">
            {t("failedPlan")}: {p.error?.message ?? p.error?.code ?? "?"}
          </div>
        ) : p.state === "merged" ? (
          <div className="notice">
            {t("mergedNote")} <span className="digest">{short(p.merged_snapshot_digest ?? "", 16)}…</span>
          </div>
        ) : null}
        {s && offered ? (
          <>
            <div className="stamps">
              <Stamp
                kind={offered.integrity === false ? "bad" : offered.integrity ? "ok" : "warn"}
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
            <div className="entry">
              <h2 className="sc">{t("diff")}</h2>
              <div className="scroll">
                <table className="tbl">
                  <thead>
                    <tr>
                      <th>{tb("module")}</th>
                      <th className="num">{t("addedByThem")}</th>
                      <th className="num">{t("addedByUs")}</th>
                      <th className="num">{t("removed")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {MODULES.map((m) => {
                      const row = s.modules[m];
                      return (
                        <tr key={m}>
                          <td className="t">{m}</td>
                          <td className="num">{row?.added_by_them ?? 0}</td>
                          <td className="num">{row?.added_by_us ?? 0}</td>
                          <td className="num">{row?.removed ?? 0}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
            <div className="entry">
              <h2 className="sc">
                {t("verdicts")} · {s.verdicts.length}
              </h2>
              <p className="muted" style={{ fontSize: ".9rem" }}>
                {Object.entries(s.verdict_counts)
                  .map(([k, v]) => `${v} ${k}`)
                  .join(" · ")}
              </p>
              <div className="scroll">
                <table className="tbl">
                  <thead>
                    <tr>
                      <th>block</th>
                      <th>{tb("module")}</th>
                      <th>{t("verdict")}</th>
                      <th>{t("issue")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {s.verdicts.map((v) => (
                      <tr key={v.block}>
                        <td className="t">
                          {v.title ?? <span className="digest">{short(v.block, 16)}…</span>}
                          {v.title ? <span className="detail digest">{short(v.block)}</span> : null}
                        </td>
                        <td>
                          <Chip>{v.memory_type}</Chip>
                        </td>
                        <td>
                          <Chip kind={VERDICT_KIND[v.status] ?? "warn"} icon={v.status === "validated" ? "check" : v.status === "pending_review" ? "warn" : "x"}>
                            {v.status}
                          </Chip>
                        </td>
                        <td className="muted" style={{ fontSize: ".85rem" }}>
                          {v.issues.join("; ")}
                          {v.conflicts_with.length ? ` · ${t("conflictsWith")} ${v.conflicts_with.map((c) => short(c)).join(", ")}` : ""}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
            {s.attribution ? (
              <div className="entry">
                <h2 className="sc">{t("strategy")}</h2>
                <div className="scroll">
                  <table className="tbl">
                    <thead>
                      <tr>
                        <th>strategy</th>
                        <th className="num">parents</th>
                        <th>{t("snapshotsKept")}</th>
                        <th>{t("theirSig")}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {Object.values(s.attribution).map((st) => (
                        <tr key={st.strategy}>
                          <td className="t">{st.strategy}</td>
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
              </div>
            ) : null}
            {p.state === "planned" || p.state === "blocked" ? (
              <details className="entry">
                <summary>{t("mergeCli")}</summary>
                <p className="read" style={{ fontSize: ".98rem", margin: ".6rem 0" }}>
                  {t("mergeText")}
                </p>
                <CopyCommand command={p.merge_commands} pre />
              </details>
            ) : null}
          </>
        ) : null}
      </div>
      <aside className="gloss">
        <section>
          <h2 className="sc">{t("offered")}</h2>
          <dl>
            <dt>digest</dt>
            <dd className="digest" style={{ overflowWrap: "anywhere" }}>
              {p.source_snapshot_digest ? short(p.source_snapshot_digest, 16) + "…" : "—"}
            </dd>
            <dt>{t("ancestor")}</dt>
            <dd>
              <span className="digest">{p.ancestor_digest ? short(p.ancestor_digest) : "—"}</span>
              {s ? (
                <>
                  <br />
                  <span className="muted">{s.is_noop ? t("noop") : s.is_clean ? t("cleanWhy") : s.is_blocked ? t("blockedWhy") : t("conflictsWhy")}</span>
                </>
              ) : null}
            </dd>
            {s ? (
              <>
                <dt>{tb("blocks")}</dt>
                <dd>+{added}</dd>
                <dt>{t("snapshots")}</dt>
                <dd>{s.collapsed}</dd>
              </>
            ) : null}
            <dt>{t("stanceLabel")}</dt>
            <dd>offered</dd>
          </dl>
        </section>
        <section>
          <h2 className="sc">{t("people")}</h2>
          <dl>
            <dt>{t("owner")}</dt>
            <dd>
              <span className="handle">{handle}</span>
            </dd>
            <dt>{t("contributor")}</dt>
            <dd>{p.opened_by ? <span className="handle">{p.opened_by}</span> : "—"}</dd>
          </dl>
        </section>
      </aside>
    </main>
  );
}
