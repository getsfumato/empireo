"use client";

import { useTranslations } from "next-intl";
import { useEffect, useRef, useState, type ReactNode } from "react";

import { Orbit } from "./brand/Orbit";

/** The question an irreversible action asks before it runs, in place: what will happen, then a red confirm and a quiet
 * cancel. Focus goes to the confirm; Escape or cancel puts it back where the reader started. The confirm stays busy
 * while the request is out, so a double press cannot send it twice. */
export function ConfirmPanel({ why, confirmLabel, busyLabel, cancelNamed, busy, onConfirm, onCancel }: { why: ReactNode; confirmLabel: string; busyLabel: string; cancelNamed?: string; busy: boolean; onConfirm: () => void; onCancel: () => void }) {
  const t = useTranslations("Common");
  const confirm = useRef<HTMLButtonElement>(null);
  useEffect(() => confirm.current?.focus(), []);
  return (
    <div
      className="confirm"
      role="group"
      aria-label={confirmLabel}
      onKeyDown={(e) => {
        if (e.key === "Escape" && !busy) {
          e.stopPropagation();
          onCancel();
        }
      }}
    >
      <p className="why">{why}</p>
      <span className="acts">
        <button ref={confirm} className="btn sm danger" type="button" onClick={onConfirm} disabled={busy} aria-busy={busy || undefined}>
          {busy ? <Orbit size={18} label={busyLabel} /> : null}
          <span>{busy ? busyLabel : confirmLabel}</span>
        </button>
        <button className="btn sm quiet" type="button" onClick={onCancel} disabled={busy} aria-label={cancelNamed}>
          {t("cancel")}
        </button>
      </span>
    </div>
  );
}

/** A button for an irreversible action that asks first (ConfirmPanel). `onConfirm` runs the action and throws on
 * failure; the caller shows the failure, and the question closes either way. */
export function ConfirmAction({ label, labelNamed, why, confirmLabel, busyLabel, onConfirm, disabled }: { label: string; labelNamed?: string; why: ReactNode; confirmLabel: string; busyLabel: string; onConfirm: () => Promise<void>; disabled?: boolean }) {
  const t = useTranslations("Common");
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const trigger = useRef<HTMLButtonElement>(null);
  const restore = useRef(false);
  useEffect(() => {
    if (!asking && restore.current) {
      restore.current = false;
      trigger.current?.focus();
    }
  }, [asking]);

  if (asking)
    return (
      <ConfirmPanel
        why={why}
        confirmLabel={confirmLabel}
        busyLabel={busyLabel}
        cancelNamed={labelNamed ? t("cancelNamed", { action: labelNamed }) : undefined}
        busy={busy}
        onConfirm={async () => {
          setBusy(true);
          try {
            await onConfirm();
          } catch {
            // the caller has already shown why; the question goes away and the button returns
            restore.current = true;
          } finally {
            setBusy(false);
            setAsking(false);
          }
        }}
        onCancel={() => {
          restore.current = true;
          setAsking(false);
        }}
      />
    );
  return (
    <button ref={trigger} className="btn sm" type="button" onClick={() => setAsking(true)} disabled={disabled} aria-label={labelNamed}>
      {label}
    </button>
  );
}
