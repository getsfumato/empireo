"use client";

import { useTranslations } from "next-intl";
import { useState, type FormEvent } from "react";

import { useRouter } from "@/i18n/navigation";
import { clientApi, ClientApiError } from "@/lib/client-api";

import { FieldError, fieldInvalid } from "./FieldError";

export function NewBrainForm({ owner, project, registryHost }: { owner: string; project: string; registryHost: string }) {
  const t = useTranslations("NewBrain");
  const router = useRouter();
  const [slug, setSlug] = useState("");
  const [description, setDescription] = useState("");
  const [visibility, setVisibility] = useState<"public" | "private">("private");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const errorId = "brain-slug-error";

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await clientApi(`/projects/${owner}/${project}/brains`, {
        method: "POST",
        body: JSON.stringify({ slug, description: description || null, visibility }),
      });
      router.push(`/${owner}/${project}/${slug}`);
      router.refresh();
    } catch (err) {
      setError(err instanceof ClientApiError ? err.message : t("failed"));
      setBusy(false);
    }
  }

  return (
    <form className="form" onSubmit={submit}>
      <h2 className="sc">{t("title")}</h2>
      <label>
        {t("slug")}
        <input name="slug" value={slug} onChange={(e) => setSlug(e.target.value.toLowerCase())} required maxLength={100} pattern="[a-z0-9]+(?:(?:[._]|__|-+)[a-z0-9]+)*" spellCheck={false} {...fieldInvalid(error, errorId)} />
      </label>
      <p className="muted" style={{ fontSize: ".9rem" }}>
        {t("rule")} <code className="mono">{registryHost}/{owner}/{project}-{slug || "…"}</code>
      </p>
      <label>
        {t("description")}
        <input name="description" value={description} onChange={(e) => setDescription(e.target.value)} maxLength={2000} />
      </label>
      <label>
        {t("visibility")}
        <select name="visibility" value={visibility} onChange={(e) => setVisibility(e.target.value as "public" | "private")}>
          <option value="private">{t("private")}</option>
          <option value="public">{t("public")}</option>
        </select>
      </label>
      {error ? <FieldError id={errorId}>{error}</FieldError> : null}
      <div className="row">
        <button className="btn primary" type="submit" disabled={busy || !slug} aria-busy={busy || undefined}>
          {t("create")}
        </button>
      </div>
    </form>
  );
}
