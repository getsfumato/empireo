"use client";

import { useTranslations } from "next-intl";
import { useState, type FormEvent } from "react";

import { Link, useRouter } from "@/i18n/navigation";
import { clientApi } from "@/lib/client-api";

import { useFieldError } from "./FieldError";
import { useApiError } from "./useApiError";
import { SubmitButton } from "./SubmitButton";

export function NewProjectForm({ handle, registryHost }: { handle: string; registryHost: string }) {
  const t = useTranslations("NewProject");
  const apiError = useApiError();
  const router = useRouter();
  const [slug, setSlug] = useState("");
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const field = useFieldError(error);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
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
      setError(apiError(err));
      setBusy(false);
    }
  }

  return (
    <form className="form" onSubmit={submit}>
      <label className="field short">
        <span>{t("slug")}</span>
        <input
          type="text"
          className="mono"
          name="slug"
          value={slug}
          onChange={(e) => setSlug(e.target.value.toLowerCase())}
          required
          minLength={1}
          maxLength={100}
          pattern="[a-z0-9]+(?:(?:[._]|__|-+)[a-z0-9]+)*"
          spellCheck={false}
          {...field.invalid}
        />
        <span className="desc">
          {t("rule")}{" "}
          <code>
            {registryHost}/{handle}/{slug || "…"}-&lt;brain&gt;
          </code>
        </span>
      </label>
      {field.alert}
      <label className="field short">
        <span>{t("name")}</span>
        <input type="text" name="name" value={name} onChange={(e) => setName(e.target.value)} maxLength={200} />
      </label>
      <label className="field">
        <span>{t("description")}</span>
        <textarea name="description" rows={2} value={description} onChange={(e) => setDescription(e.target.value)} maxLength={2000} />
      </label>
      <div className="formrow">
        <SubmitButton label={t("create")} busyLabel={t("creating")} loading={t("loading")} busy={busy} disabled={!slug} />
        <Link className="btn quiet" href="/projects">
          {t("cancel")}
        </Link>
      </div>
    </form>
  );
}
