"use client";

import { useTranslations } from "next-intl";
import { useState, type FormEvent } from "react";

import { useRouter } from "@/i18n/navigation";
import { clientApi, ClientApiError } from "@/lib/client-api";

import { FieldError, fieldInvalid } from "./FieldError";

export function NewProposalForm({ base, apiPath, defaultBranch }: { base: string; apiPath: string; defaultBranch: string }) {
  const t = useTranslations("Proposals");
  const router = useRouter();
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [source, setSource] = useState("");
  const [tag, setTag] = useState("latest");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const errorId = "proposal-source-error";

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const out = await clientApi<{ number: number }>(`${apiPath}/proposals`, {
        method: "POST",
        body: JSON.stringify({ title, body: body || null, source_repository: source, source_tag: tag || "latest", target_branch: defaultBranch }),
      });
      router.push(`${base}/proposals/${out.number}`);
      router.refresh();
    } catch (err) {
      setError(err instanceof ClientApiError ? err.message : t("failed"));
      setBusy(false);
    }
  }

  return (
    <form className="form" onSubmit={submit}>
      <h2 className="sc">{t("newTitle")}</h2>
      <p className="muted" style={{ fontSize: ".9rem" }}>
        {t("newLede")}
      </p>
      <label>
        {t("titleField")}
        <input name="title" value={title} onChange={(e) => setTitle(e.target.value)} required maxLength={200} />
      </label>
      <label>
        {t("source")}
        <input name="source" value={source} onChange={(e) => setSource(e.target.value)} placeholder="localhost:5050/handle/project-brain" spellCheck={false} required maxLength={300} {...fieldInvalid(error, errorId)} />
      </label>
      <label>
        {t("tag")}
        <input name="tag" value={tag} onChange={(e) => setTag(e.target.value)} maxLength={128} />
      </label>
      <label>
        {t("body")}
        <textarea name="body" value={body} onChange={(e) => setBody(e.target.value)} maxLength={4000} />
      </label>
      {error ? <FieldError id={errorId}>{error}</FieldError> : null}
      <div className="row">
        <button className="btn primary" type="submit" disabled={busy || !title.trim() || !source.trim()} aria-busy={busy || undefined}>
          {t("open")}
        </button>
      </div>
    </form>
  );
}
