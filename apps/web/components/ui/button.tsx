import { cva, type VariantProps } from "class-variance-authority";
import { Slot } from "radix-ui";
import type { ComponentProps } from "react";

import { cn } from "@/lib/utils";

/** The button of the design system. The look lives in the stylesheet (`.btn` and its modifiers in styles/forge.css
 * and styles/ui.css); the variants here only choose among those classes, so a button written by hand as
 * `className="btn sm"` and one written as `<Button size="sm">` are the same thing. */
const button = cva("btn", {
  variants: {
    variant: { default: "", primary: "primary", ghost: "ghost", quiet: "quiet", danger: "danger", link: "link" },
    size: { default: "", sm: "sm", lg: "lg" },
  },
  defaultVariants: { variant: "default", size: "default" },
});

export function Button({ className, variant, size, asChild = false, busy = false, ...props }: ComponentProps<"button"> & VariantProps<typeof button> & { asChild?: boolean; busy?: boolean }) {
  const Comp = asChild ? Slot.Root : "button";
  return <Comp className={cn(button({ variant, size }), className)} aria-busy={busy || undefined} {...props} />;
}
