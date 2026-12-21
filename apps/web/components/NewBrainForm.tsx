"use client";

import { useTranslations } from "next-intl";
import { useState, type FormEvent } from "react";

import { useRouter } from "@/i18n/navigation";
import { projectApi } from "@/lib/api-path";
import { clientApi } from "@/lib/client-api";

import { useFieldError } from "./FieldError";
import { useApiError } from "./useApiError";
import { Icon } from "./Icon";
import { SubmitButton } from "./SubmitButton";

export function NewBrainForm({ canPublish = false, owner, project, registryHost }: { canPublish?: boolean; owner: string; project: string; registryHost: string }) {
  const t = useTranslations("NewBrain");
  const apiError = useApiError();
  const router = useRouter();
  const [slug, setSlug] = useState("");
  const [description, setDescription] = useState("");
  const [visibility, setVisibility] = useState<"public" | "private">("private");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const field = useFieldError(error);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      await clientApi(`${projectApi(owner, project)}/brains`, {
        method: "POST",
        body: JSON.stringify({ slug, description: description || null, visibility }),
      });
      router.push(`/${owner}/${project}/${slug}`);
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
          placeholder={t("slugPlaceholder")}
          required
          maxLength={100}
          pattern="[a-z0-9]+(?:(?:[._]|__|-+)[a-z0-9]+)*"
          spellCheck={false}
          {...field.invalid}
        />
        <span className="desc">
          {t("rule")}{" "}
          <code>
            {registryHost}/{owner}/{project}-{slug || "<slug>"}
          </code>
        </span>
      </label>
      {field.alert}
      <label className="field">
        <span>{t("description")}</span>
        <input type="text" name="description" value={description} onChange={(e) => setDescription(e.target.value)} maxLength={2000} />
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
      <div className="formrow">
        <SubmitButton label={t("create")} busyLabel={t("creating")} loading={t("loading")} busy={busy} disabled={!slug} />
      </div>
    </form>
  );
}
