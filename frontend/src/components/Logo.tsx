import { cn } from "@/lib/utils";

/** GlucoGuard's own droplet mark (same drawing as public/favicon.svg), in the primary colour. */
export function Logo({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" aria-hidden className={cn("size-9 shrink-0", className)}>
      <rect width="32" height="32" rx="8" fill="var(--primary)" />
      <path d="M16 6c4 5 7 9 7 13a7 7 0 0 1-14 0c0-4 3-8 7-13z" fill="var(--primary-fg)" />
      <path
        d="M12.5 19.5a3.5 3.5 0 0 0 3.5 3.5"
        fill="none"
        stroke="var(--primary)"
        strokeOpacity="0.55"
        strokeWidth="1.8"
        strokeLinecap="round"
      />
    </svg>
  );
}
