"use client";

import { useTranslations } from "next-intl";
import { useState, type FormEvent } from "react";

import { useRouter } from "@/i18n/navigation";
import { projectApi } from "@/lib/api-path";
import { clientApi } from "@/lib/client-api";

import type { Credential } from "./Credentials";
import { useFieldError } from "./FieldError";
import { useApiError } from "./useApiError";
import { Icon } from "./Icon";
import { SubmitButton } from "./SubmitButton";

/** Register a brain that already lives in Docker Hub or GHCR: empireo reads it there; pushes keep going there. */
export function LinkBrainForm({ canPublish = false, owner, project, credentials }: { canPublish?: boolean; owner: string; project: string; credentials: Credential[] }) {
  const t = useTranslations("LinkBrain");
  const apiError = useApiError();
  const router = useRouter();
  const [repository, setRepository] = useState("");
  const [slug, setSlug] = useState("");
  const [visibility, setVisibility] = useState<"public" | "private">("private");
  const [credentialId, setCredentialId] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const field = useFieldError(error);
  const derived = repository.trim().toLowerCase().split("/").filter(Boolean).pop() ?? "";
  const host = repository.trim().toLowerCase().split("/")[0] ?? "";
  const usable = credentials.filter((c) => c.host === host);
  // a credential chosen for another host is no longer offered; what the select shows is what is sent
  const chosen = usable.some((c) => c.id === credentialId) ? credentialId : "";

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      const out = await clientApi<{ slug: string; index_errors: Record<string, string> }>(`${projectApi(owner, project)}/brains/link`, {
        method: "POST",
        // linking reads the registry before it answers, which can take longer than any fixed limit
        timeoutMs: null,
        body: JSON.stringify({ repository: repository.trim(), slug: slug || null, visibility, credential_id: chosen || null }),
      });
      router.push(`/${owner}/${project}/${out.slug}`);
      router.refresh();
    } catch (err) {
      setError(apiError(err));
      setBusy(false);
    }
  }

  return (
    <form className="form" onSubmit={submit}>
      <p className="muted">{t("lede")}</p>
      <label className="field">
        <span>{t("repository")}</span>
        <input
          type="text"
          className="mono"
          name="repository"
          value={repository}
          onChange={(e) => setRepository(e.target.value)}
          placeholder="docker.io/ana/handbook"
          spellCheck={false}
          required
          maxLength={300}
          {...field.invalid}
        />
      </label>
      {field.alert}
      <label className="field short">
        <span>{t("slug")}</span>
        <input
          type="text"
          className="mono"
          name="slug"
          value={slug}
          onChange={(e) => setSlug(e.target.value.toLowerCase())}
          placeholder={derived}
          maxLength={100}
          pattern="[a-z0-9]+(?:(?:[._]|__|-+)[a-z0-9]+)*"
          spellCheck={false}
        />
      </label>
      <fieldset className="field">
        <legend>{t("visibility")}</legend>
        <div className="choices">
          <label className="choice">
            <input disabled={!canPublish} type="radio" name="visibility" value="private" checked={visibility === "private"} onChange={() => setVisibility("private")} />
            <span>
              <Icon name="lock" size={16} />
              <b>{t("private")}</b>
              <small>{t("privateNote")}</small>
            </span>
          </label>
          <label className="choice">
            <input disabled={!canPublish} type="radio" name="visibility" value="public" checked={visibility === "public"} onChange={() => setVisibility("public")} />
            <span>
              <Icon name="globe" size={16} />
              <b>{t("public")}</b>
              <small>{t("publicNote")}</small>
            </span>
          </label>
        </div>
      </fieldset>
      <label className="field short">
        <span>{t("credential")}</span>
        <span className="sel wide">
          <select name="credential" value={chosen} onChange={(e) => setCredentialId(e.target.value)}>
            <option value="">{t("anonymous")}</option>
            {usable.map((c) => (
              <option key={c.id} value={c.id}>
                {c.label ?? c.host} · {c.username}
              </option>
            ))}
          </select>
          <Icon name="down" size={13} />
        </span>
        <span className="desc">{t("credentialHint")}</span>
      </label>
      <div className="formrow">
        <SubmitButton label={t("link")} busyLabel={t("linking")} loading={t("loading")} busy={busy} disabled={!repository.trim()} />
      </div>
    </form>
  );
}
