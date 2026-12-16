import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { BrainRow } from "@/components/BrainRow";
import { Icon } from "@/components/Icon";
import { Plate } from "@/components/Plate";
import { Link } from "@/i18n/navigation";
import type { Locale } from "@/i18n/routing";
import { apiFetch, type ProjectOut } from "@/lib/api";
import { canWrite } from "@/lib/brains";
import { requireOnboarded } from "@/lib/session";

const REGISTRY_HOST = process.env.NEXT_PUBLIC_EMPIREO_REGISTRY_HOST ?? "localhost:5050";

/** The dashboard: every project the user owns or belongs to, each with its brains and their heads. */

export async function generateMetadata({ params }: PageProps<"/[locale]/projects">): Promise<Metadata> {
  const { locale } = await params;
  return { title: (await getTranslations({ locale, namespace: "Projects" }))("title") };
}

export default async function ProjectsPage({ params }: PageProps<"/[locale]/projects">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const me = await requireOnboarded(locale as Locale);
  const t = await getTranslations("Projects");
  const tNew = await getTranslations("NewBrain");
  const tLink = await getTranslations("LinkBrain");
  const projects = await apiFetch<ProjectOut[]>("/projects");

  return (
    <main id="main" className="forge page">
      <div className="content">
        <header className="pagehead">
          <div>
            <h1 className="title">{t("title")}</h1>
            <p className="read">{t("lede", { handle: me.handle ?? "" })}</p>
          </div>
          <Link className="btn primary" href="/new/project">
            <Icon name="plus" size={15} />
            <span>{t("newProject")}</span>
          </Link>
        </header>
        {projects.length === 0 ? (
          <section className="emptystate">
            <Plate state="void" />
            <h2 className="title">{t("emptyTitle")}</h2>
            <p className="read">{t("emptyBody")}</p>
          </section>
        ) : (
          projects.map((p) => (
            <section className="box project" key={p.id}>
              <header>
                <h2 className="pname">
                  <Link href={`/${p.owner}/${p.slug}`}>{p.name}</Link>
                </h2>
                {p.description ? <span className="muted">{p.description}</span> : null}
                <span className="push muted">
                  {t("brains", { n: p.brains.length })}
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
              {canWrite(p.role) ? (
                <footer>
                  <Link className="more" href={`/${p.owner}/${p.slug}#add`}>
                    <Icon name="plus" size={13} />
                    {tNew("title")}
                  </Link>
                  <Link className="more" href={`/${p.owner}/${p.slug}?add=link#add`}>
                    {tLink("title")}
                  </Link>
                </footer>
              ) : null}
            </section>
          ))
        )}
      </div>
      <aside className="rail">
        <section>
          <h2>{t("account")}</h2>
          <dl>
            <dt>{t("handle")}</dt>
            <dd>
              <span className="handle">@{me.handle}</span>
            </dd>
            <dt>{t("namespace")}</dt>
            <dd className="mono wrap">
              {REGISTRY_HOST}/{me.handle}
            </dd>
          </dl>
        </section>
        <section>
          <h2>{t("keys")}</h2>
          <p className="muted small">{t("keysNote")}</p>
          <Link className="more" href="/settings/keys">
            {t("keys")} <Icon name="right" size={13} />
          </Link>
        </section>
        <section>
          <h2>{t("tokens")}</h2>
          <p className="muted small">{t("tokensNote")}</p>
          <Link className="more" href="/settings/tokens">
            {t("tokens")} <Icon name="right" size={13} />
          </Link>
        </section>
      </aside>
    </main>
  );
}
