"use client";

import { useId, type ReactNode } from "react";

import { Icon } from "./Icon";

/** A form error announced as soon as it appears: the mark, then what went wrong. */
export function FieldError({ id, children }: { id: string; children: ReactNode }) {
  return (
    <p id={id} className="error" role="alert">
      <Icon name="x" size={13} />
      <span>{children}</span>
    </p>
  );
}

/** The failed control points at its alert. Nothing is set when the field is clear. */
export function fieldInvalid(error: string | null, id: string): { "aria-invalid"?: true; "aria-describedby"?: string } {
  return error ? { "aria-invalid": true, "aria-describedby": id } : {};
}

/** One generated id for a message, shared by the alert and the control that failed. */
export function useFieldError(message: string | null) {
  const id = useId();
  return {
    invalid: fieldInvalid(message, id),
    alert: message ? <FieldError id={id}>{message}</FieldError> : null,
  };
}
