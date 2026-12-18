import { Orbit } from "./brand/Orbit";

/** A form's primary action. While the request is out the button says so and carries the loader; it stays in place
 * and takes no second press (`aria-busy` stops the pointer; the form's handler ignores a repeated Enter). */
export function SubmitButton({ label, busyLabel, loading, busy, disabled = false }: { label: string; busyLabel: string; loading: string; busy: boolean; disabled?: boolean }) {
  return (
    <button className="btn primary" type="submit" disabled={disabled && !busy} aria-busy={busy || undefined}>
      {busy ? <Orbit size={20} label={loading} /> : null}
      <span>{busy ? busyLabel : label}</span>
    </button>
  );
}
