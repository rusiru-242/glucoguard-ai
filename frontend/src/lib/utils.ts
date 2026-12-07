import { clsx, type ClassValue } from "clsx";
import { extendTailwindMerge } from "tailwind-merge";

/** The design system's type scale (src/index.css @theme): font sizes, not colours, for merging. */
export const TYPE_SCALE = [
  "display-lg",
  "display-sm",
  "headline-lg",
  "headline-md",
  "headline-sm",
  "title-lg",
  "title-md",
  "body-lg",
  "body-md",
  "body-sm",
  "label-lg",
  "label-md",
  "label-sm",
  "mono-sm",
];

const twMerge = extendTailwindMerge({
  extend: {
    theme: { text: TYPE_SCALE },
  },
});

export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}
