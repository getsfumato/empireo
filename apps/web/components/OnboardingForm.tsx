"use client";

import { useTranslations } from "next-intl";
import { useEffect, useRef, useState, type FormEvent } from "react";

import { useRouter } from "@/i18n/navigation";
import { clientApi, ClientApiError } from "@/lib/client-api";
import { SITE } from "@/lib/site";

import { Orbit } from "./brand/Orbit";
import { useFieldError } from "./FieldError";
import { useApiError } from "./useApiError";
import { Dialog, DialogContent } from "./ui/dialog";

/** OCI repository name grammar, including the length the input already declares. */
const OCI_HANDLE = "[a-z0-9]+(?:(?:[._]|__|-+)[a-z0-9]+)*";
const OCI_HANDLE_RE = new RegExp(`^${OCI_HANDLE}$`);

function validHandle(value: string) {
  return value.length >= 2 && value.length <= 39 && OCI_HANDLE_RE.test(value);
}

export function OnboardingForm({ suggested, registryHost }: { suggested: string; registryHost: string }) {
  const t = useTranslations("Onboarding");
  const apiError = useApiError();
  const router = useRouter();
  const [handle, setHandle] = useState(suggested);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const moved = useRef(false);
  const field = useFieldError(error);

  // back from the confirmation, by choice or because the handle was refused: the field takes the focus again
  useEffect(() => {
    if (moved.current && !confirming) inputRef.current?.focus();
  }, [confirming]);

  function review(event: FormEvent) {
    event.preventDefault();
    if (!validHandle(handle)) return;
    setError(null);
    moved.current = true;
    setConfirming(true);
  }

  function back() {
    moved.current = true;
    setConfirming(false);
  }

  async function confirm() {
    if (busy || !confirming || !validHandle(handle)) return;
    setBusy(true);
    setError(null);
    try {
      await clientApi("/me/onboarding", { method: "POST", body: JSON.stringify({ handle }) });
      router.push("/projects");
      router.refresh();
    } catch (err) {
      setError(apiError(err));
      setBusy(false);
      if (err instanceof ClientApiError && (err.status === 409 || err.status === 422)) back();
    }
  }

  return (
    <>
      <form className="form" onSubmit={review}>
        <label className="field short">
          <span>{t("handle")}</span>
          <input
            ref={inputRef}
            type="text"
            className="mono"
            name="handle"
            value={handle}
            onChange={(e) => {
              setHandle(e.target.value.toLowerCase());
              setError(null);
            }}
            autoComplete="username"
            autoCapitalize="none"
            autoCorrect="off"
            spellCheck={false}
            title={t("pattern")}
            required
            minLength={2}
            maxLength={39}
            pattern={OCI_HANDLE}
            {...(confirming ? {} : field.invalid)}
          />
          <span className="desc">
            {t("rule")}{" "}
            <code>
              {registryHost}/{handle || "…"}
            </code>
          </span>
        </label>
        {confirming ? null : field.alert}
        <div className="formrow">
          <button className="btn primary" type="submit" disabled={busy || !validHandle(handle)}>
            {t("submit")}
          </button>
        </div>
      </form>
      {/* the choice is made once, so it is confirmed over the page: what the handle becomes, then the two ways out.
          While the request is out the dialog stays; a refused handle closes it and the reason shows under the field. */}
      <Dialog
        open={confirming}
        onOpenChange={(open) => {
          if (!open && !busy) back();
        }}
      >
        <DialogContent
          title={t("confirmTitle")}
          description={t("confirmBody")}
          onCloseAutoFocus={(event) => {
            event.preventDefault();
            inputRef.current?.focus();
          }}
        >
          <dl>
            <dt>{t("subject")}</dt>
            <dd className="mono wrap">
              {SITE.host}/{handle}
            </dd>
            <dt>{t("namespace")}</dt>
            <dd className="mono wrap">
              {registryHost}/{handle}
            </dd>
          </dl>
          {field.alert}
          <footer>
            <button className="btn ghost" type="button" disabled={busy} onClick={back}>
              {t("back")}
            </button>
            <button className="btn primary" type="button" onClick={confirm} aria-busy={busy || undefined}>
              {busy ? <Orbit size={20} label={t("loading")} /> : null}
              <span>{busy ? t("saving") : t("confirm")}</span>
            </button>
          </footer>
        </DialogContent>
      </Dialog>
    </>
  );
}
