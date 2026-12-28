import type { Metadata } from "next";
import { getFormatter, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";

import { stateKey } from "@/components/AuthenticityStamp";
import { authKind, Chip, StateWord } from "@/components/Chip";
import { CopyCommand } from "@/components/CopyCommand";
import { Digest } from "@/components/Digest";
import { EmptyBrain } from "@/components/EmptyBrain";
import { Glossary } from "@/components/Glossary";
import { HoldingNote } from "@/components/HoldingNote";
import { Icon } from "@/components/Icon";
import { TrustGloss } from "@/components/TrustGloss";
import { VerdictStamps, type VerdictCopy } from "@/components/VerdictStamps";
import { Link } from "@/i18n/navigation";
import type { Locale } from "@/i18n/routing";
import { pushCommand, signCommand } from "@/lib/commands";
import { requireOnboarded } from "@/lib/session";
import { MODULES } from "@/lib/api";
import { authenticityOf, canWrite, getBrain, getHistory, signerName } from "@/lib/brains";
import { atTag, snapshotAnchor, snapshotHref } from "@/lib/format";
import { GLOSSARY_IDS, GlossAnchor } from "@/lib/glossary";

/** The layout's title template reaches the pages below it, not this one beside it, so the whole title is written here. */
export async function generateMetadata({ params }: PageProps<"/[locale]/[handle]/[project]/[brain]">): Promise<Metadata> {
  const { locale, handle, project, brain } = await params;
  const t = await getTranslations({ locale, namespace: "Brain.tabs" });
  return { title: { absolute: `${t("overview")} · ${brain} · ${handle}/${project} · Empireo` } };
}

/** The overview of a brain: its head with the two verdicts, the five modules, the latest snapshots; beside them what
 * it is, who may sign it, and what it is made of. */
export default async function BrainPage({ params, searchParams }: PageProps<"/[locale]/[handle]/[project]/[brain]">) {
  const { locale, handle, project, brain } = await params;
  const query = await searchParams;
  setRequestLocale(locale);
  const tag = typeof query.tag === "string" && query.tag ? query.tag : undefined;
  // the entry and the two stamps need only the brain; the history (who declared the head, the latest snapshots) streams
  // in after them, so the first facts never wait on it
  const data = await getBrain(handle, project, brain, tag);
  const t = await getTranslations("Brain");
  const format = await getFormatter();
  const base = `/${handle}/${project}/${brain}`;
  const head = data.head;
  const snapshot = data.snapshot;
  const writer = canWrite(data.role);
  const publisher = writer && !snapshot && data.brain.provider !== "external" ? await requireOnboarded(locale as Locale) : null;
  const registry = process.env.NEXT_PUBLIC_EMPIREO_REGISTRY_HOST ?? "localhost:5050";
  const auth = authenticityOf(data);
  const authState = auth.state;

  const tagName = head?.tag ?? data.brain.default_tag;
  const push = pushCommand(data.pull_reference, data.brain.default_tag);
  // the remedy is a command that runs as pasted: the one active key when the trust root holds exactly one, otherwise a
  // placeholder the shell reads as a word (never <key>, which zsh and bash read as a redirect)
  const active = data.trust_root.filter((k) => k.active);
  const signKey = active.length === 1 ? active[0].fingerprint : "KEY_FINGERPRINT";
  const sign = signCommand(brain, signKey, data.pull_reference, tagName);
  const needsAction = authState === "unsigned" || authState === "attributable" || authState === "unauthorized";
  const remedy = writer && needsAction;
  const stamps: VerdictCopy = {
    integrity: t("integrity"),
    intact: t("intact"),
    integrityFailed: t("integrityFailed"),
    unverified: t("unverified"),
    intactWhy: (n) => t("intactWhy", { n }),
    intactWhyUnknown: t("intactWhyUnknown"),
    integrityFailedWhy: t("integrityFailedWhy"),
    unverifiedWhy: t("unverifiedWhy"),
    authenticity: t("authenticity"),
    state: {
      authorized: t("state.authorized"),
      unsigned: t("state.unsigned"),
      attributable: t("state.attributable"),
      unauthorized: t("state.unauthorized"),
      unknown: t("state.unknown"),
    },
    overviewWhy: {
      authorized: t("overviewWhy.authorized"),
      unsigned: t("overviewWhy.unsigned"),
      attributable: t("overviewWhy.attributable"),
      unauthorized: t("overviewWhy.unauthorized"),
      unknown: t("overviewWhy.unknown"),
    },
    indexVerdict: t("indexVerdict"),
  };
  const claimed = active.some((k) => !k.handle);
  const created = snapshot?.created_at ? new Date(snapshot.created_at) : null;

  const signer = head?.signers.find((s) => s.in_trust_root) ?? null;
  const signedBy = signer ? signerName(data, signer.fingerprint) : null;
  const total = MODULES.reduce((n, m) => n + (head?.module_summary[m]?.block_count ?? 0), 0);

  return (
    <main id="main" className="forge">
      <div className="content">
        <HoldingNote holding={data.holding} />
        {head && snapshot ? (
          <>
            <section className="headbar" aria-labelledby="head-h">
              <h2 className="sr" id="head-h">
                {t("head")}
              </h2>
              <div className="who">
                {signedBy ? (
                  <>
                    <span className="avatar sm" aria-hidden="true">
                      {signedBy.replace(/^@/, "").charAt(0).toUpperCase()}
                    </span>
                    <b>{signedBy}</b>
                  </>
                ) : null}
                <Digest value={snapshot.digest} n={16} bold href={`${atTag(`${base}/history`, tag)}#${snapshotAnchor(snapshot.digest)}`} />
                <Chip>{t("headMarker")}</Chip>
                <span className="muted facts">
                  {created ? (
                    <time dateTime={snapshot.created_at!} title={format.dateTime(created, { dateStyle: "medium", timeStyle: "short" })}>
                      {format.relativeTime(created)}
                    </time>
                  ) : (
                    "—"
                  )}
                  <Suspense fallback={null}>
                    <DeclaredBy tag={tag} handle={handle} project={project} brain={brain} digest={snapshot.digest} unsigned={authState === "unsigned"} />
                  </Suspense>
                  {" · "}
                  {t("blocksN", { n: snapshot.block_count })} ·{" "}
                  {/* a merge head: the count leads to the second parent, the one the first-parent line does not show */}
                  {snapshot.parents.length > 1 ? (
                    <Link href={snapshotHref(`${base}/history`, snapshot.parents[1], tag)}>{t("parentCount", { n: snapshot.parents.length })}</Link>
                  ) : (
                    t("parentCount", { n: snapshot.parents.length })
                  )}
                </span>
                <Link className="count" href={atTag(`${base}/history`, tag)}>
                  <Icon name="history" size={14} />
                  {head.history_count === null || head.history_count === undefined ? `— ${t("snapshots")}` : t("snapshotsN", { n: head.history_count })}
                </Link>
              </div>
              <VerdictStamps data={data} copy={stamps} glossaryBase={base} />
            </section>
            {needsAction ? (
              <div className="remedy">
                <p>{t(`remedy.${authState}`)}</p>
                {writer && authState === "unsigned" ? sign ? <CopyCommand command={sign} pre what={t("signCommand")} /> : <p className="muted">{t("commandUnavailable")}</p> : null}
                {writer && authState === "unsigned" && active.length !== 1 ? <p className="note">{t("signKeyHint")}</p> : null}
                {writer && claimed ? <p className="note">{t.rich("claimedHint", { keys: (chunks) => <Link href="/settings/keys">{chunks}</Link> })}</p> : null}
              </div>
            ) : null}
            {/* an unsigned head already says no key vouches for anyone; the actor note only adds news over a signature */}
            {auth.unvouched && authState !== "unsigned" ? (
              <Suspense fallback={null}>
                <UnvouchedNote tag={tag} handle={handle} project={project} brain={brain} digest={snapshot.digest} />
              </Suspense>
            ) : null}
            <section className="box" aria-labelledby="modules-h">
              <header>
                <b id="modules-h">{t("modulesCount", { n: MODULES.length })}</b>
                <span className="muted">{t("blocksInHead", { n: snapshot.block_count })}</span>
              </header>
              <div className="scroll">
                <table className="tbl">
                  <caption className="sr">{t("modulesCaption")}</caption>
                  <thead>
                    <tr>
                      <th scope="col">{t("module")}</th>
                      <th scope="col" className="num">
                        {t("blocksHeader")}
                      </th>
                      <th scope="col" className="root">
                        <GlossAnchor id={GLOSSARY_IDS.merkleRoot} samePage>
                          {t("root")}
                        </GlossAnchor>
                      </th>
                      <th scope="col" className="idx">
                        {t("index")}
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {MODULES.map((m) => {
                      const info = head.module_summary[m];
                      return (
                        <tr key={m}>
                          <td className="t">
                            <i className={`sw ${m}`} aria-hidden="true" />
                            <Link href={atTag(`${base}/modules/${m}`, tag)}>{m}</Link>
                            <span className="detail">{t(`moduleDesc.${m}`)}</span>
                          </td>
                          <td className="num">{typeof info?.block_count === "number" ? format.number(info.block_count) : "—"}</td>
                          <td className="root">{info?.root ? <Digest value={info.root} /> : <span className="muted">—</span>}</td>
                          <td className="idx">{info?.embedding_model ? t("vectorIndex", { model: info.embedding_model.split("@")[0] }) : t("none")}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </section>
            <section className="activity" aria-labelledby="activity-h">
              <header>
                <h2 id="activity-h">{t("activity")}</h2>
                <Link className="more" href={atTag(`${base}/history`, tag)}>
                  {t("allHistory")} · {typeof head.history_count === "number" ? format.number(head.history_count) : "—"} <Icon name="right" size={13} />
                </Link>
              </header>
              <Suspense fallback={<LatestSkeleton />}>
                <LatestSnapshots tag={tag} handle={handle} project={project} brain={brain} head={snapshot.digest} />
              </Suspense>
            </section>
          </>
        ) : (
          <EmptyBrain
            title={t("emptyTitle")}
            body={data.brain.provider === "external" ? t.rich("emptyExternal", { settings: (chunks) => <Link href={`${base}/settings`}>{chunks}</Link> }) : t("emptyBody")}
            extra={publisher?.handle ? (
              <>
                <Link href="/settings/tokens">{t("createAccessToken")}</Link>
                <CopyCommand command={`vitruvio registry login ${registry} --username ${publisher.handle} --token-stdin`} what={t("loginCommand")} />
                {push ? <CopyCommand command={push} what={t("pushCommand")} /> : <p className="muted">{t("commandUnavailable")}</p>}
              </>
            ) : null}
          />
        )}
      </div>
      <aside className="rail">
        <section>
          <h2>{t("about")}</h2>
          {data.brain.description ? <p className="read">{data.brain.description}</p> : null}
          <dl>
            <dt>{t("project")}</dt>
            <dd>
              <Link href={`/${handle}/${project}`}>
                {handle}/{project}
              </Link>
            </dd>
            {snapshot ? (
              <>
                <dt>{t("blocks")}</dt>
                <dd className="mono">{format.number(snapshot.block_count)}</dd>
                <dt>{t("snapshots")}</dt>
                <dd className="mono">{typeof head?.history_count === "number" ? format.number(head.history_count) : "—"}</dd>
              </>
            ) : null}
          </dl>
        </section>
        <TrustGloss data={data} hint={!remedy} samePage />
        {/* one tag is already named in the header; the list earns its place when there is a choice */}
        {head && data.tags.length > 1 ? (
          <section>
            <h2>{t("tags")}</h2>
            <ul className="tags">
              {data.tags.map((tg) => (
                <li key={tg.tag}>
                  <span className="mono">{tg.tag}</span>
                  <span className="muted">{tg.branch ?? t("release")}</span>
                </li>
              ))}
            </ul>
          </section>
        ) : null}
        {head && total > 0 ? (
          <section>
            <h2>{t("composition")}</h2>
            <div className="bar" role="img" aria-label={t("compositionLabel")}>
              {MODULES.map((m) => {
                const n = head.module_summary[m]?.block_count ?? 0;
                return n ? <i key={m} className={m} style={{ flex: n }} title={`${m}: ${n}`} /> : null;
              })}
            </div>
            <ul className="legend">
              {MODULES.map((m) => (
                <li key={m}>
                  <i className={`sw ${m}`} aria-hidden="true" />
                  <span>{m}</span>
                  <span className="num">{format.number((head.module_summary[m]?.block_count ?? 0) / total, { style: "percent", maximumFractionDigits: 1 })}</span>
                </li>
              ))}
            </ul>
          </section>
        ) : null}
        <Glossary />
      </aside>
    </main>
  );
}

/** The head's actors as the snapshot declares them: declared, not vouched (attribution is the authenticity stamp's job),
 * and marked unsigned when no signature stands behind the head at all. */
const headActors = async (handle: string, project: string, brain: string, digest: string, tag?: string) => {
  const recent = await getHistory(handle, project, brain, 3, 0, tag).catch(() => []);
  return (recent.find((s) => s.digest === digest)?.actors ?? []).map((a) => (typeof a === "string" ? a : a.id));
};

async function DeclaredBy({ tag, handle, project, brain, digest, unsigned }: { tag?: string; handle: string; project: string; brain: string; digest: string; unsigned: boolean }) {
  const t = await getTranslations("Brain");
  const actors = await headActors(handle, project, brain, digest, tag);
  if (!actors.length) return null;
  return (
    <>
      {` · ${t("by")} ${actors.join(", ")}`}
      {unsigned ? ` (${t("unsignedMark")})` : ""}
    </>
  );
}

async function UnvouchedNote({ tag, handle, project, brain, digest }: { tag?: string; handle: string; project: string; brain: string; digest: string }) {
  const t = await getTranslations("Brain");
  const actors = await headActors(handle, project, brain, digest, tag);
  return actors.length ? <p className="note">{t("actorsUnvouched", { actors: actors.join(", ") })}</p> : null;
}

async function LatestSnapshots({ tag, handle, project, brain, head }: { tag?: string; handle: string; project: string; brain: string; head: string | null }) {
  const t = await getTranslations("Brain");
  const format = await getFormatter();
  const base = `/${handle}/${project}/${brain}`;
  const latest = await getHistory(handle, project, brain, 3, 0, tag).catch(() => []);
  if (!latest.length) return <p className="muted">{t("noHistory")}</p>;
  return (
    <ul className="commits rail rise">
      {latest.map((s) => {
        const actor = s.actors?.[0];
        const who = actor ? (typeof actor === "string" ? actor : actor.id) : "";
        return (
          <li key={s.digest}>
            <i className={s.digest === head ? "dot head" : "dot"} aria-hidden="true" />
            <Digest value={s.digest} n={8} bold href={`${atTag(`${base}/history`, tag)}#${snapshotAnchor(s.digest)}`} />
            <Chip kind={authKind(s.authenticity)}>
              <StateWord state={s.authenticity} word={t(`state.${stateKey(s.authenticity)}`)} />
            </Chip>
            <span className="who">{who}</span>
            {s.created_at ? <time dateTime={s.created_at}>{format.relativeTime(new Date(s.created_at))}</time> : <time>—</time>}
          </li>
        );
      })}
    </ul>
  );
}

/** Three rows the size of the real ones, so the page does not jump when the history arrives. */
function LatestSkeleton() {
  return (
    <ul className="commits rail" aria-hidden="true">
      {[0, 1, 2].map((i) => (
        <li key={i}>
          <i className="dot" />
          <span className="sk w60" />
          <span className="sk w80" />
          <span className="sk w40" />
          <span className="sk w30" />
        </li>
      ))}
    </ul>
  );
}
