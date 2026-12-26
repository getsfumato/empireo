"use client";

import { useEffect, useState, type CSSProperties } from "react";

import { Icon } from "@/components/Icon";

/** A toast: something finished somewhere the reader is not looking. It says what happened, stays a few seconds and
 * leaves; it never asks for anything and never carries the only copy of an error (errors stay beside their form). */
export type Toast = { id: number; title: string; body?: string; icon?: string; bad?: boolean };

const LIFE = 3500; // as drawn in design/v2/motion
const BAD_LIFE = 8000; // what failed takes longer to read
const life = (t: Omit<Toast, "id">) => (t.bad ? BAD_LIFE : LIFE);
let next = 1;
let push: (toast: Toast) => void = () => {};

export function toast(message: Omit<Toast, "id">) {
  push({ ...message, id: next++ });
}

/** The one place toasts appear, mounted once in the root layout. A polite live region: it does not steal focus. */
export function Toaster() {
  const [toasts, setToasts] = useState<Toast[]>([]);
  useEffect(() => {
    push = (incoming) => {
      setToasts((current) => [...current.slice(-2), incoming]);
      window.setTimeout(() => setToasts((current) => current.filter((t) => t.id !== incoming.id)), life(incoming));
    };
    return () => {
      push = () => {};
    };
  }, []);
  return (
    <div className="toaster" role="status" aria-live="polite">
      {toasts.map((t) => (
        <div key={t.id} style={{ "--life": life(t) + "ms" } as CSSProperties} className={t.bad ? "toast bad" : "toast"}>
          <Icon name={t.icon ?? (t.bad ? "x" : "check")} />
          <b>{t.title}</b>
          {t.body ? <p>{t.body}</p> : null}
        </div>
      ))}
    </div>
  );
}
