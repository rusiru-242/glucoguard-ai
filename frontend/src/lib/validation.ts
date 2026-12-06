/** Client-side checks built from the API schema ranges (the API re-validates everything). */
import { z } from "zod";
import { ALL_FIELDS, type FieldDef } from "./fields";
import { PATIENT_ID } from "./payload";

// No runtime code generation: zod 4's JIT probes `new Function`, which the production CSP
// (script-src 'self', no 'unsafe-eval') blocks and reports as a violation.
z.config({ jitless: true });

function fieldSchema(f: FieldDef) {
  return z.string().superRefine((raw, ctx) => {
    const v = raw.trim();
    if (v === "") return;
    if (f.kind === "number" || f.kind === "integer") {
      const n = Number(v);
      if (!Number.isFinite(n)) {
        ctx.addIssue({ code: "custom", message: "Enter a number" });
        return;
      }
      if (f.kind === "integer" && !Number.isInteger(n)) {
        ctx.addIssue({ code: "custom", message: "Enter a whole number" });
      }
      if (f.min !== null && n < f.min) {
        ctx.addIssue({
          code: "custom",
          message: `Must be at least ${f.min}${f.unit ? ` ${f.unit}` : ""}`,
        });
      }
      if (f.max !== null && n > f.max) {
        ctx.addIssue({
          code: "custom",
          message: `Must be at most ${f.max}${f.unit ? ` ${f.unit}` : ""}`,
        });
      }
    } else if ((f.kind === "enum" || f.kind === "coded") && f.options.length) {
      const ok = f.options.some((o) => o.value === v || o.label === v);
      if (!ok && !(f.kind === "coded" && Number.isNaN(Number(v)))) {
        ctx.addIssue({ code: "custom", message: "Choose one of the listed values" });
      }
    } else if (f.kind === "boolean" && v !== "true" && v !== "false") {
      ctx.addIssue({ code: "custom", message: "Choose yes or no" });
    }
  });
}

/** Keys contain dots (section.field), so they are flattened with a separator for RHF. */
export const SEP = "__";
export const toKey = (id: string) => id.replace(".", SEP);
export const fromKey = (key: string) => key.replace(SEP, ".");

export const formSchema = z.object({
  [PATIENT_ID]: z.string().max(100, "At most 100 characters"),
  ...Object.fromEntries(ALL_FIELDS.map((f) => [toKey(f.id), fieldSchema(f)])),
});

export type FormShape = Record<string, string>;
