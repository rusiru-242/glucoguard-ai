/** Client-side checks built from the API schema ranges (the API re-validates everything). */
import { z } from "zod";
import { ALL_FORM_FIELDS, type FieldDef } from "./fields";
import { codeSystem } from "./icd9";
import { TOGGLES } from "./layout";
import { PATIENT_ID } from "./payload";

const DIAGNOSIS = /^hospital_encounter\.diag_\d$/;

// No runtime code generation: zod 4's JIT probes `new Function`, which the production CSP
// (script-src 'self', no 'unsafe-eval') blocks and reports as a violation.
z.config({ jitless: true });

function fieldSchema(f: FieldDef) {
  return z.string().superRefine((raw, ctx) => {
    const v = raw.trim();
    if (v === "") return;
    if (DIAGNOSIS.test(f.id)) {
      if (!codeSystem(v)) {
        ctx.addIssue({
          code: "custom",
          message: "Enter an ICD-9 code (e.g. 428, 250.83, V57) or an ICD-10 code (e.g. I50.9)",
        });
      }
      return;
    }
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

const AGE = toKey("demographics.age_years");
const AGE_AT_DIAGNOSIS = toKey("diabetes.age_at_diagnosis");

export const formSchema = z
  .object({
    [PATIENT_ID]: z.string().max(100, "At most 100 characters"),
    ...Object.fromEntries(TOGGLES.map((t) => [t, z.string()])),
    ...Object.fromEntries(ALL_FORM_FIELDS.map((f) => [toKey(f.id), fieldSchema(f)])),
  })
  .superRefine((v, ctx) => {
    // the API rejects an age at diagnosis above the age (Module B input check)
    const age = Number((v as Record<string, string>)[AGE] || NaN);
    const at = Number((v as Record<string, string>)[AGE_AT_DIAGNOSIS] || NaN);
    if (Number.isFinite(age) && Number.isFinite(at) && at > age) {
      ctx.addIssue({
        code: "custom",
        path: [AGE_AT_DIAGNOSIS],
        message: "Cannot be greater than the age",
      });
    }
  });

export type FormShape = Record<string, string>;
