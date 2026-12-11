import { getFormatter, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";

import { stateKey } from "@/components/AuthenticityStamp";
import { authKind, Chip } from "@/components/Chip";
import { CopyCommand } from "@/components/CopyCommand";
import { Digest } from "@/components/Digest";
import { EmptyBrain } from "@/components/EmptyBrain";
import { Glossary } from "@/components/Glossary";
import { Icon } from "@/components/Icon";
import { Runhead } from "@/components/Runhead";
import { TagSelect } from "@/components/TagSelect";
import { TrustGloss } from "@/components/TrustGloss";
import { VerdictStamps, type VerdictCopy } from "@/components/VerdictStamps";
import { Link } from "@/i18n/navigation";
import { MODULES } from "@/lib/api";
import { authenticityOf, canWrite, getBrain, getHistory } from "@/lib/brains";
import { snapshotAnchor } from "@/lib/format";
import { GLOSSARY_IDS, GlossAnchor } from "@/lib/glossary";

/** The repository page: the head as an entry, the two verdict stamps, the five modules, and the gloss. */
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
  const auth = authenticityOf(data);
  const authState = auth.state;

  const tagName = head?.tag ?? data.brain.default_tag;
  const pull = `vitruvio dist pull \\\n  ${data.pull_reference} \\\n  --tag ${tagName}`;
  const push = `vitruvio dist push ${data.pull_reference} --tag ${data.brain.default_tag}`;
  // the remedy is a command that runs as pasted: the one active key when the trust root holds exactly one, otherwise a
  // placeholder the shell reads as a word (never <key>, which zsh and bash read as a redirect)
  const active = data.trust_root.filter((k) => k.active);
  const signKey = active.length === 1 ? active[0].fingerprint : "KEY_FINGERPRINT";
  // joined by && so a failed signature never pushes an unsigned head again
  const sign = `vitruvio --brain ${brain} auth sign ${signKey} && \\\n  vitruvio --brain ${brain} dist push \\\n  ${data.pull_reference} \\\n  --tag ${tagName}`;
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

  return (
    <main id="main" className="folio">
      <div className="margin">
        <Runhead head="EMPIREO" plate="rings" />
      </div>
      <div className="text">
        <div className="entry">
          <div className="titleline">
            <h1>{brain}</h1>
            <Chip icon={data.brain.visibility === "public" ? "globe" : "lock"}>{t(data.brain.visibility)}</Chip>
            {data.brain.provider === "external" ? (
              <Chip kind="mono">
                {t("external")} · {data.brain.repository.split("/")[0]}
              </Chip>
            ) : null}
          </div>
          {data.brain.description ? <p className="read">{data.brain.description}</p> : null}
        </div>
        {head && snapshot ? (
          <>
            <section className="entry" aria-labelledby="head-h">
              <div className="line">
                <h2 className="no" id="head-h">
                  {t("head")}
                </h2>
                <TagSelect base={base} current={head.tag} defaultTag={data.brain.default_tag} tags={data.tags.map((h) => ({ tag: h.tag, branch: h.branch }))} />
                {data.tags.length < 2 ? (
                  <span className="no">
                    {head.tag}
                    {head.branch ? ` · ${head.branch}` : ""}
                  </span>
                ) : null}
              </div>
              <div className="line">
                <Digest value={snapshot.digest} n={16} bold href={`${base}/history#${snapshotAnchor(snapshot.digest)}`} />
                <span className="muted">
                  {created ? (
                    <time dateTime={snapshot.created_at!} title={format.dateTime(created, { dateStyle: "medium", timeStyle: "short" })}>
                      {format.relativeTime(created)}
                    </time>
                  ) : (
                    "—"
                  )}
                  <Suspense fallback={null}>
                    <DeclaredBy handle={handle} project={project} brain={brain} digest={snapshot.digest} unsigned={authState === "unsigned"} />
                  </Suspense>
                  {" · "}
                  {snapshot.block_count} {t("blocks")} ·{" "}
                  {/* a merge head: the count leads to the second parent, the one the first-parent line does not show */}
                  {snapshot.parents.length > 1 ? (
                    <Link href={`${base}/history#${snapshotAnchor(snapshot.parents[1])}`}>{t("parentCount", { n: snapshot.parents.length })}</Link>
                  ) : (
                    t("parentCount", { n: snapshot.parents.length })
                  )}
                </span>
              </div>
            </section>
            <section aria-labelledby="verdicts-h">
              <h2 className="sr" id="verdicts-h">
                {t("verdicts")}
              </h2>
              <VerdictStamps data={data} copy={stamps} glossaryBase={base} />
              {needsAction ? (
                <div className="remedy">
                  <p>{t(`remedy.${authState}`)}</p>
                  {writer && authState === "unsigned" ? <CopyCommand command={sign} pre what={t("signCommand")} /> : null}
                  {writer && authState === "unsigned" && active.length !== 1 ? <p className="note">{t("signKeyHint")}</p> : null}
                  {writer && claimed ? <p className="note">{t.rich("claimedHint", { keys: (chunks) => <Link href="/settings/keys">{chunks}</Link> })}</p> : null}
                </div>
              ) : null}
              {/* an unsigned head already says no key vouches for anyone; the actor note only adds news over a signature */}
              {auth.unvouched && authState !== "unsigned" ? (
                <Suspense fallback={null}>
                  <UnvouchedNote handle={handle} project={project} brain={brain} digest={snapshot.digest} />
                </Suspense>
              ) : null}
            </section>
            <div className="scroll">
              <table className="tbl stack">
                <caption className="sr">{t("modulesCaption")}</caption>
                <thead>
                  <tr>
                    <th scope="col">{t("module")}</th>
                    <th scope="col" className="num">
                      {t("blocksHeader")}
                    </th>
                    <th scope="col">
                      <GlossAnchor id={GLOSSARY_IDS.merkleRoot} samePage>
                        {t("root")}
                      </GlossAnchor>
                    </th>
                    <th scope="col">{t("index")}</th>
                  </tr>
                </thead>
                <tbody>
                  {MODULES.map((m) => {
                    const info = head.module_summary[m];
                    return (
                      <tr key={m}>
                        <td className="t">
                          <Link href={`${base}/modules/${m}`}>{m}</Link>
                          <span className="detail">{t(`moduleDesc.${m}`)}</span>
                        </td>
                        <td className="num" data-label={t("blocksHeader")}>
                          {info ? info.block_count : "—"}
                        </td>
                        <td>{info?.root ? <Digest value={info.root} /> : <span className="muted">—</span>}</td>
                        <td className="muted">{info?.embedding_model ? t("vectorIndex", { model: info.embedding_model.split("@")[0] }) : t("none")}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </>
        ) : (
          <EmptyBrain
            title={t("emptyTitle")}
            body={data.brain.provider === "external" ? t.rich("emptyExternal", { settings: (chunks) => <Link href={`${base}/settings`}>{chunks}</Link> }) : t("emptyBody")}
            extra={data.brain.provider === "external" ? null : <CopyCommand command={push} what={t("pushCommand")} />}
          />
        )}
      </div>
      <aside className="gloss">
        <TrustGloss data={data} hint={!remedy} samePage />
        {head ? (
          <section>
            <h2 className="sc">{t("latest")}</h2>
            <Suspense fallback={<p className="muted">{t("loading")}</p>}>
              <LatestSnapshots handle={handle} project={project} brain={brain} head={snapshot?.digest ?? null} />
            </Suspense>
            <p className="more">
              <Link href={`${base}/history`}>
                {t("allHistory")} · {head.history_count ?? "—"} <Icon name="chev" />
              </Link>
            </p>
          </section>
        ) : null}
        {/* one tag is already named on the head line; the list earns its place when there is a choice */}
        {head && data.tags.length > 1 ? (
          <section>
            <h2 className="sc">{t("tags")}</h2>
            <ul className="tags">
              {data.tags.map((tg) => (
                <li key={tg.tag}>
                  {tg.branch ? <Icon name="branch" /> : null}
                  <span className="mono">{tg.tag}</span> <span className="muted">{tg.branch ? `· ${tg.branch}` : `· ${t("release")}`}</span>
                </li>
              ))}
            </ul>
          </section>
        ) : null}
        {head ? (
          <section>
            <h2 className="sc">{t("pull")}</h2>
            <CopyCommand command={pull} pre what={t("pullCommand")} />
          </section>
        ) : null}
        <Glossary />
      </aside>
    </main>
  );
}

/** The head's actors as the snapshot declares them: declared, not vouched (attribution is the authenticity stamp's job),
 * and marked unsigned when no signature stands behind the head at all. */
const headActors = async (handle: string, project: string, brain: string, digest: string) => {
  const recent = await getHistory(handle, project, brain, 3).catch(() => []);
  return (recent.find((s) => s.digest === digest)?.actors ?? []).map((a) => (typeof a === "string" ? a : a.id));
};

async function DeclaredBy({ handle, project, brain, digest, unsigned }: { handle: string; project: string; brain: string; digest: string; unsigned: boolean }) {
  const t = await getTranslations("Brain");
  const actors = await headActors(handle, project, brain, digest);
  if (!actors.length) return null;
  return (
    <>
      {` · ${t("by")} ${actors.join(", ")}`}
      {unsigned ? ` (${t("unsignedMark")})` : ""}
    </>
  );
}

async function UnvouchedNote({ handle, project, brain, digest }: { handle: string; project: string; brain: string; digest: string }) {
  const t = await getTranslations("Brain");
  const actors = await headActors(handle, project, brain, digest);
  return actors.length ? <p className="note">{t("actorsUnvouched", { actors: actors.join(", ") })}</p> : null;
}

async function LatestSnapshots({ handle, project, brain, head }: { handle: string; project: string; brain: string; head: string | null }) {
  const t = await getTranslations("Brain");
  const format = await getFormatter();
  const base = `/${handle}/${project}/${brain}`;
  const latest = await getHistory(handle, project, brain, 3).catch(() => []);
  return (
    <ol className="latest">
      {latest.map((s) => (
        <li key={s.digest}>
          <span className="line">
            <Digest value={s.digest} n={12} bold href={`${base}/history#${snapshotAnchor(s.digest)}`} />
            {authKind(s.authenticity) ? (
              <Chip kind={authKind(s.authenticity)}>
                <span title={s.authenticity}>{t(`state.${stateKey(s.authenticity)}`)}</span>
              </Chip>
            ) : null}
          </span>
          <span className="muted">
            {s.created_at ? format.dateTime(new Date(s.created_at), { dateStyle: "medium" }) : "—"}
            {s.digest === head ? ` · ${t("headMarker")}` : ""}
          </span>
        </li>
      ))}
    </ol>
  );
}
