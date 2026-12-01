import { notFound } from "next/navigation";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { Chip } from "@/components/Chip";
import { Icon } from "@/components/Icon";
import { NotInstalledNote } from "@/components/NotInstalledNote";
import { Runhead } from "@/components/Runhead";
import { TrustGloss } from "@/components/TrustGloss";
import { Link } from "@/i18n/navigation";
import { kb, MODULES, short, type BlocksOut } from "@/lib/api";
import { getBrain } from "@/lib/brains";
import { getBlocks, NotInstalled } from "@/lib/reader";

const LIMIT = 80;

/** A module as a table: every block with its title, kind, origin, who claims it and whether a signature vouches. */
export default async function ModulePage({ params, searchParams }: PageProps<"/[locale]/[handle]/[project]/[brain]/modules/[type]">) {
  const { locale, handle, project, brain, type } = await params;
  const query = await searchParams;
  setRequestLocale(locale);
  const moduleType = MODULES.find((item) => item === type);
  if (!moduleType) notFound();
  const data = await getBrain(handle, project, brain);
  const t = await getTranslations("Modules");
  const tb = await getTranslations("Brain");
  const base = `/${handle}/${project}/${brain}`;
  const apiPath = `/b/${handle}/${project}/${brain}`;
  const offset = Math.max(0, Number(query.offset ?? 0) || 0);
  const q = typeof query.q === "string" ? query.q : "";
  let blocks: BlocksOut | null = null;
  let state: string | null = null;
  if (data.head) {
    try {
      blocks = await getBlocks(apiPath, type, offset, LIMIT, q);
    } catch (err) {
      if (err instanceof NotInstalled) state = err.state;
      else throw err;
    }
  }
  const summary = data.head?.module_summary ?? {};
  const kinds: Record<string, number> = {};
  for (const r of blocks?.rows ?? []) kinds[r.kind ?? "—"] = (kinds[r.kind ?? "—"] ?? 0) + 1;

  return (
    <main id="main" className="folio">
      <div className="margin">
        <Runhead head="PARADISO · XXII · STELLE FISSE" plate="folio" />
      </div>
      <div className="text">
        <div className="entry">
          <h1>{type}</h1>
          <p className="read">{tb(`moduleDesc.${moduleType}`)}</p>
          {summary[type]?.root ? (
            <p className="meta">
              <span className="digest" title={summary[type].root ?? ""}>
                root {short(summary[type].root ?? "")}…
              </span>
              <span>
                {summary[type].block_count ?? 0} {tb("blocks")}
              </span>
            </p>
          ) : null}
        </div>
        <div className="modtabs">
          {MODULES.map((m) => (
            <Link key={m} className={`btn sm${m === type ? " on" : ""}`} href={`${base}/modules/${m}`} aria-current={m === type ? "page" : undefined}>
              {m} <span className="count">{summary[m]?.block_count ?? "—"}</span>
            </Link>
          ))}
        </div>
        {!data.head ? (
          <p className="muted">{tb("emptyTitle")}</p>
        ) : state !== null ? (
          <NotInstalledNote state={state} />
        ) : blocks ? (
          <>
            <form className="rowtools" method="get">
              <label className="search">
                <Icon name="search" />
                <input type="search" name="q" defaultValue={q} placeholder={t("filter")} aria-label={t("filter")} />
              </label>
              <span className="pager">
                {t("showing")} {blocks.matched === 0 ? 0 : offset + 1}–{Math.min(offset + blocks.rows.length, blocks.matched)} {t("of")} {blocks.matched}
                {offset > 0 ? (
                  <Link className="btn sm" href={`${base}/modules/${type}?offset=${Math.max(0, offset - LIMIT)}${q ? `&q=${encodeURIComponent(q)}` : ""}`} aria-label={t("prev")}>
                    ‹
                  </Link>
                ) : null}
                {offset + blocks.rows.length < blocks.matched ? (
                  <Link className="btn sm" href={`${base}/modules/${type}?offset=${offset + LIMIT}${q ? `&q=${encodeURIComponent(q)}` : ""}`} aria-label={t("next")}>
                    <Icon name="chev" />
                  </Link>
                ) : null}
              </span>
            </form>
            <div className="scroll">
              <table className="tbl">
                <thead>
                  <tr>
                    <th>{t("title")}</th>
                    <th>{type === "canonical" ? t("media") : t("kind")}</th>
                    <th>{t("author")}</th>
                    <th>{t("identity")}</th>
                  </tr>
                </thead>
                <tbody>
                  {blocks.rows.map((r) => {
                    const claim = r.authorship?.claims?.[0];
                    const detail = r.detail ?? "";
                    return (
                      <tr key={r.block_id}>
                        <td className="t w">
                          <Link href={`${base}/blocks/${r.block_id}`}>{r.title || t("untitled")}</Link>
                          {detail ? <span className="detail">{detail.length > 140 ? detail.slice(0, 140) + "…" : detail}</span> : null}
                          {r.origin && r.origin !== detail ? (
                            <span className="detail mono" style={{ overflowWrap: "anywhere" }}>
                              {r.origin.length > 90 ? r.origin.slice(0, 90) + "…" : r.origin}
                            </span>
                          ) : null}
                        </td>
                        <td>{type === "canonical" ? <span className="muted">{r.media_type ?? "—"}{r.size ? ` · ${kb(r.size)}` : ""}</span> : <Chip>{r.kind ?? "—"}</Chip>}</td>
                        <td>
                          <span className="muted" style={{ fontSize: ".85rem" }}>
                            {claim?.actor?.id ?? "—"}
                          </span>
                        </td>
                        <td>
                          {claim ? claim.actor_verified ? <Chip kind="ok" icon="check">{t("verified")}</Chip> : <Chip kind="warn">{t("claimed")}</Chip> : <span className="faint">·</span>}
                          <span className="detail digest" title={r.block_id}>
                            {short(r.block_id)}
                          </span>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </>
        ) : null}
      </div>
      <aside className="gloss">
        {blocks ? (
          <section>
            <h2 className="sc">{t("kinds")}</h2>
            <dl>
              {Object.entries(kinds)
                .sort((a, b) => b[1] - a[1])
                .map(([k, v]) => (
                  <div key={k} style={{ display: "contents" }}>
                    <dt>{k}</dt>
                    <dd>{v}</dd>
                  </div>
                ))}
            </dl>
            <p className="muted" style={{ marginTop: ".5rem", fontSize: ".8rem" }}>
              {t("ofRows", { n: blocks.rows.length })}
            </p>
          </section>
        ) : null}
        <TrustGloss data={data} />
      </aside>
    </main>
  );
}
