"use client";

import { Button } from "./ui/button";
import { useTranslations } from "next-intl";
import { useEffect, useRef, useState, type FormEvent } from "react";

import { useRouter } from "@/i18n/navigation";
import type { BrainOut, BrainSummary } from "@/lib/api";
import { brainApi } from "@/lib/api-path";
import { pushCommand } from "@/lib/commands";
import { clientApi } from "@/lib/client-api";

import { Orbit } from "./brand/Orbit";
import { ConfirmPanel } from "./ConfirmAction";
import { CopyCommand } from "./CopyCommand";
import { useFieldError } from "./FieldError";
import { useApiError } from "./useApiError";
import { Icon } from "./Icon";
import { toast } from "./ui/toast";

/** The brain's description, visibility and default tag, and a re-read of the registry. What finished says so in a
 * toast; what failed stays beside the control that failed. */
export function BrainSettings({ canPublish = false, owner, project, brain, holding, ocr }: { canPublish?: boolean; owner: string; project: string; brain: BrainSummary; holding?: BrainOut["holding"]; ocr?: BrainOut["ocr"] }) {
  const t = useTranslations("BrainSettings");
  const apiError = useApiError();
  const tb = useTranslations("Brain");
  const router = useRouter();
  const [visibility, setVisibility] = useState(brain.visibility);
  const [description, setDescription] = useState(brain.description ?? "");
  const [defaultTag, setDefaultTag] = useState(brain.default_tag);
  // a choice only stands for the recipient and the state it was made on: when the page comes back with another, it is
  // the saved answer that shows
  const asked = `${ocr?.recipient} ${ocr?.enabled}`;
  const [answer, setAnswer] = useState<{ asked: string; yes: boolean } | null>(null);
  const readsScans = answer?.asked === asked ? answer.yes : !!ocr?.enabled;
  const [formError, setFormError] = useState<string | null>(null);
  const [syncError, setSyncError] = useState<string | null>(null);
  const [busy, setBusy] = useState<"save" | "sync" | null>(null);
  // going public is asked before it is saved: the panel replaces the buttons until the reader confirms or cancels
  const [askPublic, setAskPublic] = useState(false);
  const goingPublic = brain.visibility === "private" && visibility === "public";
  // the question only stands while the choice is still "public": switching back to private withdraws it
  const asking = askPublic && goingPublic;
  // when the question closes (cancel, Escape, a save that failed or finished) the focus returns to Save
  const form = useRef<HTMLFormElement>(null);
  const wasAsking = useRef(false);
  useEffect(() => {
    if (wasAsking.current && !asking) form.current?.querySelector<HTMLButtonElement>('button[type="submit"]')?.focus();
    wasAsking.current = asking;
  }, [asking]);
  const saved = useFieldError(formError);
  const synced = useFieldError(syncError);
  const path = brainApi(owner, project, brain.slug);

  function submit(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    if (goingPublic) setAskPublic(true);
    else void save();
  }

  async function save() {
    if (busy) return;
    setBusy("save");
    setFormError(null);
    setSyncError(null);
    try {
      // the recipient the page named goes along, so a yes is never taken for somebody else; off also withdraws an
      // older yes to a recipient the operator no longer uses
      const scans = ocr && canPublish ? { ocr_recipient: readsScans ? ocr.recipient : "" } : {};
      await clientApi(path, { method: "PATCH", body: JSON.stringify({ visibility, description, default_tag: defaultTag, ...scans }) });
      toast({ title: t("saved") });
      router.refresh();
    } catch (err) {
      setFormError(apiError(err));
    } finally {
      setBusy(null);
      setAskPublic(false);
    }
  }

  async function sync() {
    if (busy) return;
    setBusy("sync");
    setFormError(null);
    setSyncError(null);
    try {
      const out = await clientApi<{ head: { tag: string; authenticity: string } | null }>(`${path}/sync`, { method: "POST", timeoutMs: null });
      toast({ icon: "history", title: t("syncedTitle"), body: out.head ? t("synced", { tag: out.head.tag, state: out.head.authenticity }) : t("syncedEmpty") });
      router.refresh();
    } catch (err) {
      setSyncError(apiError(err));
    } finally {
      setBusy(null);
    }
  }

  const choice = (value: "public" | "private", icon: string, note: string) => (
    <label className="choice">
      <input disabled={!canPublish} type="radio" name="visibility" value={value} checked={visibility === value} onChange={() => setVisibility(value)} />
      <span>
        <Icon name={icon} size={16} />
        <b>{t(value)}</b>
        <small>{note}</small>
      </span>
    </label>
  );

  return (
    <>
      <form className="form" onSubmit={submit} ref={form}>
        <h3>{t("general")}</h3>
        <label className="field">
          <span>{t("description")}</span>
          <textarea name="description" rows={2} value={description} onChange={(e) => setDescription(e.target.value)} maxLength={2000} {...saved.invalid} />
        </label>
        <fieldset className="field">
          <legend>{t("visibility")}</legend>
          <div className="choices">
            {choice("public", "globe", t("publicNote"))}
            {choice("private", "lock", t("privateNote"))}
          </div>
          <p className="hint">{t("visibilityHint")}</p>
        </fieldset>
        <label className="field short">
          <span>{t("defaultTag")}</span>
          <input type="text" className="mono" name="default_tag" value={defaultTag} onChange={(e) => setDefaultTag(e.target.value)} spellCheck={false} autoCapitalize="none" maxLength={128} />
        </label>
        {ocr ? (
          <fieldset className="field">
            <legend>{t("scans")}</legend>
            <label className="check">
              <input className="switch" type="checkbox" name="ocr" disabled={!canPublish} checked={readsScans} onChange={(e) => setAnswer({ asked, yes: e.target.checked })} />
              <span>{t("scansRead", { recipient: ocr.recipient })}</span>
            </label>
            <p className="hint">{t("scansHint", { recipient: ocr.recipient })}</p>
          </fieldset>
        ) : null}
        {saved.alert}
        {asking ? (
          <ConfirmPanel
            why={brain.provider === "external" ? t("publicWhyExternal", { repository: brain.repository }) : t("publicWhy", { repository: brain.repository })}
            confirmLabel={t("publicConfirm")}
            busyLabel={t("saving")}
            busy={busy === "save"}
            onConfirm={() => void save()}
            onCancel={() => setAskPublic(false)}
          />
        ) : (
          <div className="formrow">
            <Button variant="primary" type="submit" disabled={!!busy} busy={busy === "save"}>
              {busy === "save" ? <Orbit size={20} label={t("loading")} /> : null}
              <span>{busy === "save" ? t("saving") : t("save")}</span>
            </Button>
            <Button type="button" onClick={sync} disabled={!!busy} busy={busy === "sync"}>
              {busy === "sync" ? <Orbit size={20} label={t("loading")} /> : <Icon name="history" size={15} />}
              <span>{busy === "sync" ? t("syncing") : t("sync")}</span>
            </Button>
            {synced.alert}
          </div>
        )}
      </form>
      <section className="plain">
        <h2>{t("publish")}</h2>
        <p className="muted">{brain.provider === "external" ? t("publishExternal", { host: brain.repository.split("/")[0] }) : t("publishHint")}</p>
        {brain.provider === "external" ? (
          <p className="mono muted wrap">{brain.repository}</p>
        ) : (
          <PushCommand reference={brain.repository} tag={brain.default_tag} what={tb("pushCommand")} unavailable={tb("commandUnavailable")} />
        )}
        {holding ? <p className="muted">{t("branches", { count: holding.branches, limit: holding.branch_limit ?? -1 })}</p> : null}
      </section>
    </>
  );
}

/** The push command for a hosted brain, or why there is none (lib/commands). */
function PushCommand({ reference, tag, what, unavailable }: { reference: string; tag: string; what: string; unavailable: string }) {
  const command = pushCommand(reference, tag);
  return command ? <CopyCommand command={command} what={what} /> : <p className="muted">{unavailable}</p>;
}
