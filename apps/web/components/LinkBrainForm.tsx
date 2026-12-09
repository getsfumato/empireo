"use client";

import { useTranslations } from "next-intl";
import { useState, type FormEvent } from "react";

import { useRouter } from "@/i18n/navigation";
import { clientApi, ClientApiError } from "@/lib/client-api";

import type { Credential } from "./Credentials";
import { FieldError, fieldInvalid } from "./FieldError";

/** Register a brain that already lives in Docker Hub or GHCR: empireo reads it there; pushes keep going there. */
export function LinkBrainForm({ owner, project, credentials }: { owner: string; project: string; credentials: Credential[] }) {
  const t = useTranslations("LinkBrain");
  const router = useRouter();
  const [repository, setRepository] = useState("");
  const [slug, setSlug] = useState("");
  const [visibility, setVisibility] = useState<"public" | "private">("private");
  const [credentialId, setCredentialId] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const errorId = "link-repository-error";
  const derived = repository.trim().toLowerCase().split("/").filter(Boolean).pop() ?? "";
  const host = repository.trim().toLowerCase().split("/")[0] ?? "";
  const usable = credentials.filter((c) => c.host === host);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const out = await clientApi<{ slug: string; index_errors: Record<string, string> }>(`/projects/${owner}/${project}/brains/link`, {
        method: "POST",
        body: JSON.stringify({ repository: repository.trim(), slug: slug || null, visibility, credential_id: credentialId || null }),
      });
      router.push(`/${owner}/${project}/${out.slug}`);
      router.refresh();
    } catch (err) {
      setError(err instanceof ClientApiError ? err.message : t("failed"));
      setBusy(false);
    }
  }

  return (
    <form className="form" onSubmit={submit}>
      <h2 className="sc">{t("title")}</h2>
      <p className="muted" style={{ fontSize: ".9rem" }}>
        {t("lede")}
      </p>
      <label>
        {t("repository")}
        <input name="repository" value={repository} onChange={(e) => setRepository(e.target.value)} placeholder="docker.io/alexfiorenza/facultad-simulacion" spellCheck={false} required maxLength={300} {...fieldInvalid(error, errorId)} />
      </label>
      <label>
        {t("slug")}
        <input name="slug" value={slug} onChange={(e) => setSlug(e.target.value.toLowerCase())} placeholder={derived} maxLength={100} pattern="[a-z0-9]+(?:(?:[._]|__|-+)[a-z0-9]+)*" spellCheck={false} />
      </label>
      <label>
        {t("visibility")}
        <select name="visibility" value={visibility} onChange={(e) => setVisibility(e.target.value as "public" | "private")}>
          <option value="private">{t("private")}</option>
          <option value="public">{t("public")}</option>
        </select>
      </label>
      <label>
        {t("credential")}
        <select name="credential" value={credentialId} onChange={(e) => setCredentialId(e.target.value)}>
          <option value="">{t("anonymous")}</option>
          {usable.map((c) => (
            <option key={c.id} value={c.id}>
              {c.label ?? c.host} · {c.username}
            </option>
          ))}
        </select>
      </label>
      <p className="muted" style={{ fontSize: ".9rem" }}>
        {t("credentialHint")}
      </p>
      {error ? <FieldError id={errorId}>{error}</FieldError> : null}
      <div className="row">
        <button className="btn primary" type="submit" disabled={busy || !repository.trim()} aria-busy={busy || undefined}>
          {t("link")}
        </button>
      </div>
    </form>
  );
}
