"use client";

import { useTranslations } from "next-intl";
import { useState, type FormEvent } from "react";

import { useRouter } from "@/i18n/navigation";
import { clientApi, ClientApiError } from "@/lib/client-api";

import { FieldError, fieldInvalid } from "./FieldError";

export function NewProjectForm({ handle }: { handle: string }) {
  const t = useTranslations("NewProject");
  const router = useRouter();
  const [slug, setSlug] = useState("");
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const errorId = "project-slug-error";

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const created = await clientApi<{ owner: string; slug: string }>("/projects", {
        method: "POST",
        body: JSON.stringify({ slug, name: name || null, description: description || null }),
      });
      router.push(`/${created.owner}/${created.slug}`);
      router.refresh();
    } catch (err) {
      setError(err instanceof ClientApiError ? err.message : t("failed"));
      setBusy(false);
    }
  }

  return (
    <form className="form" onSubmit={submit}>
      <label>
        {t("slug")}
        <input name="slug" value={slug} onChange={(e) => setSlug(e.target.value.toLowerCase())} required minLength={1} maxLength={100} pattern="[a-z0-9]+(?:(?:[._]|__|-+)[a-z0-9]+)*" spellCheck={false} {...fieldInvalid(error, errorId)} />
      </label>
      <p className="muted" style={{ fontSize: ".9rem" }}>
        {t("rule")} <code>{handle}/{slug || "…"}</code>
      </p>
      <label>
        {t("name")}
        <input name="name" value={name} onChange={(e) => setName(e.target.value)} maxLength={200} />
      </label>
      <label>
        {t("description")}
        <input name="description" value={description} onChange={(e) => setDescription(e.target.value)} maxLength={2000} />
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
