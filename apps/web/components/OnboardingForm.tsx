"use client";

import { useTranslations } from "next-intl";
import { useState, type FormEvent } from "react";

import { useRouter } from "@/i18n/navigation";
import { clientApi, ClientApiError } from "@/lib/client-api";

import { FieldError, fieldInvalid } from "./FieldError";

/** OCI repository name grammar. An invalid handle never reaches the confirmation or the POST. */
const OCI_HANDLE = "[a-z0-9]+(?:(?:[._]|__|-+)[a-z0-9]+)*";
const OCI_HANDLE_RE = new RegExp(`^${OCI_HANDLE}$`);

export function OnboardingForm({ suggested }: { suggested: string }) {
  const t = useTranslations("Onboarding");
  const router = useRouter();
  const [handle, setHandle] = useState(suggested);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const errorId = "onboarding-handle-error";

  function review(event: FormEvent) {
    event.preventDefault();
    if (!OCI_HANDLE_RE.test(handle)) return;
    setError(null);
    setConfirming(true);
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!confirming || !OCI_HANDLE_RE.test(handle)) return;
    setBusy(true);
    setError(null);
    try {
      await clientApi("/me/onboarding", { method: "POST", body: JSON.stringify({ handle }) });
      router.push("/projects");
      router.refresh();
    } catch (err) {
      setError(err instanceof ClientApiError ? err.message : t("failed"));
      setBusy(false);
    }
  }

  if (confirming) {
    return (
      <form className="form" onSubmit={submit}>
        <h2 className="sc">{t("confirmTitle")}</h2>
        <p className="read">{t("confirmBody")}</p>
        <p className="mono">empireo.sh/{handle}</p>
        <p className="muted" style={{ fontSize: ".9rem" }}>
          {t("namespace")} <code className="mono">{handle}</code>
        </p>
        {error ? <FieldError id={errorId}>{error}</FieldError> : null}
        <div className="row">
          <button className="btn primary" type="submit" disabled={busy} aria-busy={busy || undefined}>
            {t("confirm")}
          </button>
          <button
            className="btn"
            type="button"
            disabled={busy}
            onClick={() => {
              setConfirming(false);
              setError(null);
            }}
          >
            {t("back")}
          </button>
        </div>
      </form>
    );
  }

  return (
    <form className="form" onSubmit={review}>
      <label>
        {t("handle")}
        <input
          name="handle"
          value={handle}
          onChange={(e) => {
            setHandle(e.target.value);
            setError(null);
          }}
          autoComplete="username"
          spellCheck={false}
          required
          minLength={2}
          maxLength={39}
          pattern={OCI_HANDLE}
          {...fieldInvalid(error, errorId)}
        />
      </label>
      <p className="muted" style={{ fontSize: ".9rem" }}>
        {t("rule")} <code>empireo.sh/{handle || "…"}</code>
      </p>
      {error ? <FieldError id={errorId}>{error}</FieldError> : null}
      <div className="row">
        <button className="btn primary" type="submit" disabled={busy || handle.length < 2}>
          {t("submit")}
        </button>
      </div>
    </form>
  );
}
