"use client";

import { useTranslations } from "next-intl";
import { useEffect, useId, useRef, useState, type ReactNode } from "react";

import { Orbit } from "./brand/Orbit";

/** The question an irreversible action asks before it runs, in place: what will happen, then a red confirm and a quiet
 * cancel (`cancelLabel` when the action itself is called cancelling). Focus goes to the confirm, which is described by the consequence, so a screen reader says both. While the
 * request is out the confirm only marks itself busy (aria-disabled): it keeps the focus and ignores presses, so a
 * double press cannot send it twice. Escape or cancel leave, and the caller puts the focus back. */
export function ConfirmPanel({ why, confirmLabel, busyLabel, cancelLabel, cancelNamed, busy, onConfirm, onCancel }: { why: ReactNode; confirmLabel: string; busyLabel: string; cancelLabel?: string; cancelNamed?: string; busy: boolean; onConfirm: () => void; onCancel: () => void }) {
  const t = useTranslations("Common");
  const confirm = useRef<HTMLButtonElement>(null);
  const whyId = useId();
  useEffect(() => confirm.current?.focus(), []);
  return (
    <div
      className="confirm"
      role="group"
      aria-label={confirmLabel}
      aria-describedby={whyId}
      onKeyDown={(e) => {
        if (e.key === "Escape" && !busy) {
          e.stopPropagation();
          onCancel();
        }
      }}
    >
      <p className="why" id={whyId}>
        {why}
      </p>
      <span className="acts">
        <button ref={confirm} className="btn sm danger" type="button" onClick={() => !busy && onConfirm()} aria-disabled={busy || undefined} aria-busy={busy || undefined} aria-describedby={whyId}>
          {busy ? (
            <span aria-hidden="true">
              <Orbit size={18} label="" />
            </span>
          ) : null}
          <span>{busy ? busyLabel : confirmLabel}</span>
        </button>
        <button className="btn sm quiet" type="button" onClick={onCancel} disabled={busy} aria-label={cancelNamed}>
          {cancelLabel ?? t("cancel")}
        </button>
      </span>
    </div>
  );
}

/** A button for an irreversible action that asks first (ConfirmPanel). `onConfirm` runs the action and throws on
 * failure; the caller shows the failure. The focus goes back to the button on cancel, on Escape and on failure; on
 * success the button may be gone with its row, so `focusAfter` says where the reader continues. `onAsking` lets a
 * caller hold back other actions while the question is open; with `asking` the caller also decides which question is
 * open, so a list can keep to one at a time. */
export function ConfirmAction({ label, labelNamed, why, confirmLabel, busyLabel, cancelLabel, onConfirm, focusAfter, asking: controlled, onAsking, disabled }: { label: string; labelNamed?: string; why: ReactNode; confirmLabel: string; busyLabel: string; cancelLabel?: string; onConfirm: () => Promise<void>; focusAfter?: () => void; asking?: boolean; onAsking?: (asking: boolean) => void; disabled?: boolean }) {
  const t = useTranslations("Common");
  const [own, setOwn] = useState(false);
  const asking = controlled ?? own;
  const [busy, setBusy] = useState(false);
  const trigger = useRef<HTMLButtonElement>(null);
  const restore = useRef(false);
  useEffect(() => {
    if (!asking && restore.current) {
      restore.current = false;
      trigger.current?.focus();
    }
  }, [asking]);

  const ask = (now: boolean) => {
    setOwn(now);
    onAsking?.(now);
  };

  if (asking)
    return (
      <ConfirmPanel
        why={why}
        confirmLabel={confirmLabel}
        busyLabel={busyLabel}
        cancelLabel={cancelLabel}
        cancelNamed={labelNamed ? t("cancelNamed", { action: labelNamed }) : undefined}
        busy={busy}
        onConfirm={async () => {
          setBusy(true);
          let done = false;
          try {
            await onConfirm();
            done = true;
          } catch {
            // the caller has already shown why; the question goes away and the button takes the focus back
          } finally {
            setBusy(false);
            if (done && focusAfter) focusAfter();
            else restore.current = true;
            ask(false);
          }
        }}
        onCancel={() => {
          restore.current = true;
          ask(false);
        }}
      />
    );
  return (
    <button ref={trigger} className="btn sm" type="button" onClick={() => ask(true)} disabled={disabled} aria-label={labelNamed}>
      {label}
    </button>
  );
}
