import * as React from "react";
import { cn } from "@/lib/utils";

export const fieldClass =
  "h-10 w-full rounded-md border border-border bg-surface px-3 text-body-md text-fg transition-colors duration-150 ease-out placeholder:text-muted hover:border-primary/50 aria-[invalid=true]:border-critical";

export const Input = React.forwardRef<
  HTMLInputElement,
  React.InputHTMLAttributes<HTMLInputElement>
>(function Input({ className, ...props }, ref) {
  return <input ref={ref} className={cn(fieldClass, className)} {...props} />;
});

export const Select = React.forwardRef<
  HTMLSelectElement,
  React.SelectHTMLAttributes<HTMLSelectElement>
>(function Select({ className, ...props }, ref) {
  return <select ref={ref} className={cn(fieldClass, "pr-8", className)} {...props} />;
});

export function Label({ className, ...props }: React.LabelHTMLAttributes<HTMLLabelElement>) {
  return <label className={cn("text-label-lg text-fg", className)} {...props} />;
}
