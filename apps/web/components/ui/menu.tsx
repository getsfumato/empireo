"use client";

import { DropdownMenu as Radix } from "radix-ui";
import type { ComponentProps } from "react";

import { cn } from "@/lib/utils";

/** A menu that opens from its trigger: the keyboard, the typeahead and the focus return are Radix's; the look is
 * `.menu` (styles/ui.css). */
export const Menu = Radix.Root;
export const MenuTrigger = Radix.Trigger;

export function MenuContent({ className, align = "end", ...props }: ComponentProps<typeof Radix.Content>) {
  return (
    <Radix.Portal>
      <Radix.Content className={cn("menu pop", className)} align={align} sideOffset={6} {...props} />
    </Radix.Portal>
  );
}

export function MenuLabel(props: ComponentProps<typeof Radix.Label>) {
  return <Radix.Label className="group" {...props} />;
}

export function MenuItem({ className, danger = false, ...props }: ComponentProps<typeof Radix.Item> & { danger?: boolean }) {
  return <Radix.Item className={cn(danger && "danger", className)} {...props} />;
}

/** One of a set, as in the tag selector: the chosen one carries `aria-checked` and its check mark. */
export const MenuRadioGroup = Radix.RadioGroup;
export function MenuRadioItem(props: ComponentProps<typeof Radix.RadioItem>) {
  return <Radix.RadioItem {...props} />;
}

export function MenuSeparator() {
  return <Radix.Separator asChild><hr /></Radix.Separator>;
}
