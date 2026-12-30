"use client";

import { useTranslations } from "next-intl";
import { useEffect, useId, useRef, useState, type FormEvent, type ReactNode } from "react";

import { Orbit } from "./brand/Orbit";
import { useFieldError } from "./FieldError";

/** A button for what cannot be undone and takes a lot with it: it opens a panel with what is lost, and acts only once
 * `word` is typed. `onConfirm` leaves the page when it is done, so the panel stays busy; when it throws, `explain` says
 * why beside the field. `disabled` holds the action back while something else of the page is on its way. */
export function TypedConfirm({ word, losses, open, type, confirm, busyLabel, onConfirm, explain, onBusy, disabled = false }: { word: string; losses: ReactNode[]; open: string; type: ReactNode; confirm: string; busyLabel: string; onConfirm: () => Promise<void>; explain: (err: unknown) => string; onBusy?: (busy: boolean) => void; disabled?: boolean }) {
  const tc = useTranslations("Common");
  const lossesId = useId();
  const [asking, setAsking] = useState(false);
  const [typed, setTyped] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const field = useFieldError(error);
  const input = useRef<HTMLInputElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const opened = useRef(false);
  useEffect(() => {
    if (asking) input.current?.focus();
    else if (opened.current) trigger.current?.focus();
    opened.current = asking;
  }, [asking]);

  const working = (now: boolean) => {
    setBusy(now);
    onBusy?.(now);
  };

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy || disabled || typed.trim() !== word) return;
    working(true);
    setError(null);
    try {
      await onConfirm();
    } catch (err) {
      setError(explain(err));
      working(false);
    }
  }

  const leave = () => {
    setAsking(false);
    setTyped("");
    setError(null);
  };

  if (!asking)
    return (
      <div className="formrow">
        <button ref={trigger} className="btn" type="button" onClick={() => setAsking(true)}>
          {open}
        </button>
      </div>
    );
  return (
    <form
      className="form closing"
      aria-describedby={lossesId}
      onSubmit={submit}
      onKeyDown={(e) => {
        if (e.key !== "Escape" || busy) return;
        e.stopPropagation();
        leave();
      }}
    >
      <ul className="losses" id={lossesId}>
        {losses.map((loss, i) => (
          <li key={i}>{loss}</li>
        ))}
      </ul>
      <label className="field short">
        <span>{type}</span>
        <input ref={input} type="text" className="mono" value={typed} onChange={(e) => setTyped(e.target.value)} autoComplete="off" autoCapitalize="none" spellCheck={false} aria-invalid={field.invalid["aria-invalid"]} aria-describedby={[lossesId, field.invalid["aria-describedby"]].filter(Boolean).join(" ")} />
      </label>
      {field.alert}
      <div className="formrow">
        <button className="btn danger" type="submit" disabled={!busy && (disabled || typed.trim() !== word)} aria-busy={busy || undefined}>
          {busy ? <Orbit size={18} label="" /> : null}
          <span>{busy ? busyLabel : confirm}</span>
        </button>
        <button className="btn quiet" type="button" onClick={leave} disabled={busy}>
          {tc("cancel")}
        </button>
      </div>
    </form>
  );
}
