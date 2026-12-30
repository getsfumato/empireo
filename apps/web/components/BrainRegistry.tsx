"use client";

import { useFormatter, useTranslations } from "next-intl";
import { useEffect, useState, type FormEvent } from "react";

import { Link } from "@/i18n/navigation";
import type { BrainSummary } from "@/lib/api";
import { brainApi } from "@/lib/api-path";
import { clientApi } from "@/lib/client-api";

import { Chip } from "./Chip";
import { ConfirmAction } from "./ConfirmAction";
import { CopyCommand } from "./CopyCommand";
import { useFieldError } from "./FieldError";
import { useApiError } from "./useApiError";
import { Button } from "./ui/button";

type WebhookStatus = {
  configured: boolean;
  url: string;
  secret?: string | null;
  authorization_header?: string | null;
  last_synced_at: string | null;
  sync_error_code: string | null;
};

/** Capability, sync and webhook controls for a linked brain. Write guidance appears only after a verified push. */
export function BrainRegistry({
  owner,
  project,
  brain,
  runtimeEnabled = false,
}: {
  owner: string;
  project: string;
  brain: BrainSummary;
  runtimeEnabled?: boolean;
}) {
  const t = useTranslations("BrainSettings");
  const apiError = useApiError();
  const format = useFormatter();
  const path = brainApi(owner, project, brain.slug);
  const [webhook, setWebhook] = useState<WebhookStatus | null>(null);
  const [shown, setShown] = useState<WebhookStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<"rotate" | "revoke" | null>(null);
  const field = useFieldError(error);

  useEffect(() => {
    let live = true;
    clientApi<WebhookStatus>(`${path}/webhook`)
      .then((status) => {
        if (live) setWebhook(status);
      })
      .catch((err: unknown) => {
        if (live) setError(apiError(err));
      });
    return () => {
      live = false;
    };
  }, [apiError, path]);

  async function rotate(event?: FormEvent) {
    event?.preventDefault();
    if (busy) return;
    setBusy("rotate");
    setError(null);
    try {
      const next = await clientApi<WebhookStatus>(`${path}/webhook`, { method: "POST" });
      setWebhook(next);
      setShown(next);
    } catch (err) {
      setError(apiError(err));
    } finally {
      setBusy(null);
    }
  }

  async function revoke() {
    setError(null);
    try {
      await clientApi(`${path}/webhook`, { method: "DELETE" });
      setWebhook((current) => (current ? { ...current, configured: false, secret: null, authorization_header: null } : current));
      setShown(null);
    } catch (err) {
      setError(apiError(err));
      throw err;
    }
  }

  const synced = brain.last_synced_at ?? webhook?.last_synced_at ?? null;
  const syncError = brain.sync_error_code ?? webhook?.sync_error_code ?? null;
  const syncErrorKey = syncError ? (`syncErrors.${syncError}` as "syncErrors.auth_failed") : null;
  const syncErrorText = syncErrorKey ? (t.has(syncErrorKey) ? t(syncErrorKey) : syncError) : null;

  return (
    <>
      <section className="plain">
        <h2>{t("connection")}</h2>
        <p className="chips">
          <Chip kind={brain.external_can_push ? "ok" : "warn"}>{brain.external_can_push ? t("readWrite") : t("readOnly")}</Chip>
        </p>
        <p className="muted">{brain.external_can_push ? t("writeReady") : t("readOnlyHint")}</p>
        <dl className="kv">
          <dt>{t("lastSynced")}</dt>
          <dd>{synced ? format.dateTime(new Date(synced), { dateStyle: "medium", timeStyle: "short" }) : t("neverSynced")}</dd>
          {syncError ? (
            <>
              <dt>{t("syncError")}</dt>
              <dd>{syncErrorText}</dd>
            </>
          ) : null}
        </dl>
      </section>
      <section className="plain">
        <h2>{t("webhook")}</h2>
        <p className="muted">{t("webhookHint")}</p>
        {webhook ? (
          <>
            <p className="mono wrap">{webhook.url}</p>
            <p className="muted">{webhook.configured ? t("webhookOn") : t("webhookOff")}</p>
          </>
        ) : null}
        {shown?.secret ? (
          <section className="once">
            <h3>{t("webhookOnce")}</h3>
            <CopyCommand command={shown.secret} what={t("webhookSecret")} />
            {shown.authorization_header ? <CopyCommand command={shown.authorization_header} what={t("webhookAuth")} /> : null}
            <p className="muted">{t("webhookOnceHint")}</p>
          </section>
        ) : null}
        {field.alert}
        <div className="formrow">
          <Button type="button" onClick={() => void rotate()} disabled={!!busy} busy={busy === "rotate"}>
            {webhook?.configured ? t("webhookRotate") : t("webhookCreate")}
          </Button>
          {webhook?.configured ? (
            <ConfirmAction
              label={t("webhookRevoke")}
              labelNamed={t("webhookRevoke")}
              why={t("webhookRevokeWhy")}
              confirmLabel={t("webhookRevokeConfirm")}
              busyLabel={t("webhookRevoking")}
              onConfirm={revoke}
            />
          ) : null}
        </div>
      </section>
      {brain.external_can_push ? (
        <section className="plain">
          <h2>{t("publication")}</h2>
          {runtimeEnabled ? <p className="muted">{t("publicationHint")}</p> : <p className="notice">{t("runtimeOff")}</p>}
          <p className="muted">{t("draftsHint")}</p>
          <p>
            <Link href="/settings/signing">{t("openSigning")}</Link>
          </p>
          <p className="muted">{t("raceHint")}</p>
        </section>
      ) : null}
    </>
  );
}
