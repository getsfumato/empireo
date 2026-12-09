import type { ReactNode } from "react";

/** A form error announced as soon as it appears. Vermilion-pale on pitch, the existing `.field-error` colour. */
export function FieldError({ id, children }: { id: string; children: ReactNode }) {
  return (
    <p id={id} className="field-error" role="alert">
      {children}
    </p>
  );
}

/** The failed control points at its alert. Nothing is set when the field is clear. */
export function fieldInvalid(error: string | null, id: string): { "aria-invalid"?: true; "aria-describedby"?: string } {
  return error ? { "aria-invalid": true, "aria-describedby": id } : {};
}
