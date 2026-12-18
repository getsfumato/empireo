"use client";

import { Dialog as Radix } from "radix-ui";
import type { ComponentProps, ReactNode } from "react";

import { cn } from "@/lib/utils";

/** A modal dialog: the scrim over the window and the panel on it. Focus is trapped and returned by Radix; Escape and
 * a press on the scrim close it. On a phone the panel is a sheet from the bottom (styles/ui.css). */
export const Dialog = Radix.Root;
export const DialogTrigger = Radix.Trigger;
export const DialogClose = Radix.Close;

export function DialogContent({ title, description, className, top = false, bare = false, children, ...props }: Omit<ComponentProps<typeof Radix.Content>, "title"> & { title: string; description?: ReactNode; top?: boolean; bare?: boolean }) {
  return (
    <Radix.Portal>
      <Radix.Overlay className={top ? "scrim atop" : "scrim"}>
        <Radix.Content className={cn(bare ? "bare" : "dialog", className)} aria-describedby={description ? undefined : ""} {...props}>
          {/* a bare panel (the command palette) names itself for assistive technology only */}
          <Radix.Title asChild>{bare ? <h2 className="sr-only">{title}</h2> : <h3>{title}</h3>}</Radix.Title>
          {description ? <Radix.Description>{description}</Radix.Description> : null}
          {children}
        </Radix.Content>
      </Radix.Overlay>
    </Radix.Portal>
  );
}
