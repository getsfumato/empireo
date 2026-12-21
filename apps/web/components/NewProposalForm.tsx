"use client";

import { useTranslations } from "next-intl";
import { useState, type FormEvent } from "react";

import { useRouter } from "@/i18n/navigation";
import { clientApi } from "@/lib/client-api";

import { Orbit } from "./brand/Orbit";
import { useFieldError } from "./FieldError";
import { useApiError } from "./useApiError";

export function NewProposalForm({ base, apiPath, defaultBranch }: { base: string; apiPath: string; defaultBranch: string }) {
  const t = useTranslations("Proposals");
  const apiError = useApiError();
  const router = useRouter();
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [source, setSource] = useState("");
  const [tag, setTag] = useState("latest");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const field = useFieldError(error);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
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
      setError(apiError(err));
      setBusy(false);
    }
  }

  return (
    <form className="form" onSubmit={submit}>
      <h3>{t("newTitle")}</h3>
      <p className="muted">{t("newLede")}</p>
      <label className="field">
        <span>{t("titleField")}</span>
        <input type="text" name="title" value={title} onChange={(e) => setTitle(e.target.value)} required maxLength={200} />
      </label>
      <label className="field">
        <span>{t("source")}</span>
        <input type="text" className="mono" name="source" value={source} onChange={(e) => setSource(e.target.value)} placeholder={t("sourcePlaceholder")} spellCheck={false} autoCapitalize="none" required maxLength={300} {...field.invalid} />
      </label>
      <label className="field short">
        <span>{t("tag")}</span>
        <input type="text" className="mono" name="tag" value={tag} onChange={(e) => setTag(e.target.value)} spellCheck={false} autoCapitalize="none" maxLength={128} />
      </label>
      <label className="field">
        <span>{t("body")}</span>
        <textarea name="body" rows={3} value={body} onChange={(e) => setBody(e.target.value)} maxLength={4000} />
      </label>
      {field.alert}
      <div className="formrow">
        <button className="btn primary" type="submit" disabled={!busy && (!title.trim() || !source.trim())} aria-busy={busy || undefined}>
          {busy ? <Orbit size={20} label={t("loading")} /> : null}
          <span>{busy ? t("opening") : t("open")}</span>
        </button>
      </div>
    </form>
  );
}
