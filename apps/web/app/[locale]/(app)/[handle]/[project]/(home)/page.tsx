import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { BrainRow } from "@/components/BrainRow";
import type { Credential } from "@/components/Credentials";
import { EditProject } from "@/components/EditProject";
import { Icon } from "@/components/Icon";
import { LinkBrainForm } from "@/components/LinkBrainForm";
import { Members, type Member } from "@/components/Members";
import { NewBrainForm } from "@/components/NewBrainForm";
import { Link } from "@/i18n/navigation";
import { projectApi } from "@/lib/api-path";
import { apiFetch } from "@/lib/api";
import { canWrite, getProject } from "@/lib/brains";

const REGISTRY_HOST = process.env.NEXT_PUBLIC_EMPIREO_REGISTRY_HOST ?? "localhost:5050";

/** A project: its brains, and for members the member list and the two ways of adding a brain (register a new one,
 * or link one that already lives in another registry; `?add=link` shows the second). */

export async function generateMetadata({ params }: PageProps<"/[locale]/[handle]/[project]">): Promise<Metadata> {
  const { handle, project } = await params;
  // read through the cached call the page makes anyway: a missing project is a 404, not a tab named after the address
  await getProject(handle, project);
  return { title: `${project} · ${handle}` };
}

export default async function ProjectPage({ params, searchParams }: PageProps<"/[locale]/[handle]/[project]">) {
  const { locale, handle, project } = await params;
  const query = await searchParams;
  setRequestLocale(locale);
  const p = await getProject(handle, project);
  const t = await getTranslations("Project");
  const members = p.role ? await apiFetch<Member[]>(`${projectApi(handle, project)}/members`) : [];
  const credentials = canWrite(p.role) ? await apiFetch<Credential[]>("/me/registry-credentials") : [];
  const linking = query.add === "link";
  const here = `/${p.owner}/${p.slug}`;

  return (
    <main id="main" className="forge page">
      <div className="content">
        <header className="pagehead">
          <div>
            <h1 className="title">
              <span className="muted">{p.owner}</span> <span className="muted">/</span> {p.name}
            </h1>
            {p.description ? <p className="read">{p.description}</p> : null}
          </div>
          {p.role === "owner" ? <EditProject project={{ owner: p.owner, slug: p.slug, name: p.name, description: p.description, brains: p.brains.length, linked: p.brains.filter((b) => b.provider === "external").length }} /> : null}
        </header>
        <section className="box project">
          <header>
            <h2 className="fg">{t("brains")}</h2>
            <span className="push muted">
              {t("brainsCount", { n: p.brains.length })}
            </span>
          </header>
          {p.brains.length === 0 ? (
            <p className="none">{t("noBrains")}</p>
          ) : (
            <ul className="brains rise">
              {p.brains.map((b) => (
                <BrainRow key={b.id} owner={p.owner} project={p.slug} brain={b} />
              ))}
            </ul>
          )}
        </section>
        {canWrite(p.role) ? (
          <section className="plain add" id="add">
            <h2>{t("add")}</h2>
            <nav className="seg two" aria-label={t("add")}>
              <Link href={here} scroll={false} aria-current={linking ? undefined : "true"}>
                <Icon name="plus" size={15} />
                {t("addNew")}
              </Link>
              <Link href={`${here}?add=link`} scroll={false} aria-current={linking ? "true" : undefined}>
                <Icon name="arrow" size={15} />
                {t("addLink")}
              </Link>
            </nav>
            {linking ? (
              <LinkBrainForm canPublish={p.role === "owner"} owner={p.owner} project={p.slug} credentials={credentials} />
            ) : (
              <NewBrainForm canPublish={p.role === "owner"} owner={p.owner} project={p.slug} registryHost={REGISTRY_HOST} />
            )}
          </section>
        ) : null}
      </div>
      <aside className="rail">
        {p.role ? <Members owner={p.owner} project={p.slug} initial={members} isOwner={p.role === "owner"} /> : null}
        <section>
          <h2>{t("registry")}</h2>
          <p className="mono muted wrap">
            {REGISTRY_HOST}/{p.owner}/{p.slug}-&lt;brain&gt;
          </p>
        </section>
      </aside>
    </main>
  );
}
