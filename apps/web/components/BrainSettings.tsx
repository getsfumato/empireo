"use client";

import { useTranslations } from "next-intl";
import { useState, type FormEvent } from "react";

import { useRouter } from "@/i18n/navigation";
import type { BrainSummary } from "@/lib/api";
import { clientApi, ClientApiError } from "@/lib/client-api";

import { CopyCommand } from "./CopyCommand";
import { FieldError, fieldInvalid } from "./FieldError";
import { Icon } from "./Icon";

export function BrainSettings({ owner, project, brain }: { owner: string; project: string; brain: BrainSummary }) {
  const t = useTranslations("BrainSettings");
  const router = useRouter();
  const [visibility, setVisibility] = useState(brain.visibility);
  const [description, setDescription] = useState(brain.description ?? "");
  const [defaultTag, setDefaultTag] = useState(brain.default_tag);
  const [status, setStatus] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [syncError, setSyncError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const errorId = "brain-settings-error";
  const path = `/b/${owner}/${project}/${brain.slug}`;

  async function save(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setFormError(null);
    setSyncError(null);
    setStatus(null);
    try {
      await clientApi(path, { method: "PATCH", body: JSON.stringify({ visibility, description, default_tag: defaultTag }) });
      setStatus(t("saved"));
      router.refresh();
    } catch (err) {
      setFormError(err instanceof ClientApiError ? err.message : t("failed"));
    } finally {
      setBusy(false);
    }
  }

  async function sync() {
    setBusy(true);
    setFormError(null);
    setSyncError(null);
    setStatus(null);
    try {
      const out = await clientApi<{ head: { tag: string; authenticity: string } | null }>(`${path}/sync`, { method: "POST" });
      setStatus(out.head ? t("synced", { tag: out.head.tag, state: out.head.authenticity }) : t("syncedEmpty"));
      router.refresh();
    } catch (err) {
      setSyncError(err instanceof ClientApiError ? err.message : t("failed"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <form className="form" onSubmit={save}>
        <h2 className="sc">{t("general")}</h2>
        <label>
          {t("description")}
          <input name="description" value={description} onChange={(e) => setDescription(e.target.value)} maxLength={2000} {...fieldInvalid(formError, errorId)} />
        </label>
        <label>
          {t("visibility")}
          <select name="visibility" value={visibility} onChange={(e) => setVisibility(e.target.value as "public" | "private")}>
            <option value="private">{t("private")}</option>
            <option value="public">{t("public")}</option>
          </select>
        </label>
        <p className="muted" style={{ fontSize: ".9rem" }}>
          {t("visibilityHint")}
        </p>
        <label>
          {t("defaultTag")}
          <input name="default_tag" value={defaultTag} onChange={(e) => setDefaultTag(e.target.value)} maxLength={128} />
        </label>
        {status ? <p className="notice" role="status">{status}</p> : null}
        {formError ? <FieldError id={errorId}>{formError}</FieldError> : null}
        {syncError ? <FieldError id="brain-sync-error">{syncError}</FieldError> : null}
        <div className="row">
          <button className="btn primary" type="submit" disabled={busy} aria-busy={busy || undefined}>
            {t("save")}
          </button>
          <button className="btn" type="button" onClick={sync} disabled={busy} aria-busy={busy || undefined}>
            <Icon name="sync" /> {t("sync")}
          </button>
        </div>
      </form>
      <section className="entry">
        <h2 className="sc">{t("publish")}</h2>
        <p className="muted" style={{ fontSize: ".9rem" }}>
          {brain.provider === "external" ? t("publishExternal", { host: brain.repository.split("/")[0] }) : t("publishHint")}
        </p>
        {brain.provider === "external" ? <p className="mono muted">{brain.repository}</p> : <CopyCommand command={`vitruvio dist push ${brain.repository} --tag ${brain.default_tag}`} />}
      </section>
    </>
  );
}
