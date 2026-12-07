/**
 * Diagnosis codes for the form's searchable diagnosis input (generated/icd9_codes.json, built by
 * scripts/build_icd9_codes.py from the official CMS / NCHS ICD-9-CM titles and the codes of the
 * Module C TRAIN encounters). The code patterns are the predictor's own
 * (modules/hospital_outcome/prediction/diagnosis.py). Names only: the API maps the code.
 */
import data from "@/generated/icd9_codes.json";

export interface Icd9Code {
  code: string;
  name: string;
  group: string;
}

export const ICD9_CODES: Icd9Code[] = data.codes;
const BY_CODE = new Map(ICD9_CODES.map((c) => [c.code, c]));
const ICD9 = new RegExp(data.icd9_pattern);
const ICD10 = new RegExp(data.icd10_pattern);
export const ICD10_NOTE: string = data.icd10_note;

/** The UCI data writes ICD-9 codes without leading zeros ("8" for 008). */
function uciForm(code: string): string {
  if (/^[VE]/.test(code)) return code;
  const [whole, part] = code.split(".");
  const n = String(Number.parseInt(whole!, 10));
  return part ? `${n}.${part}` : n;
}

export type CodeSystem = "icd9" | "icd10" | null;

/** ICD-9 first (the model's coding; "V57" and "E888" are read as ICD-9), then ICD-10. */
export function codeSystem(raw: string): CodeSystem {
  const v = raw.trim().toUpperCase();
  if (!v) return null;
  if (ICD9.test(v)) return "icd9";
  if (ICD10.test(v)) return "icd10";
  return null;
}

export function icd9Entry(raw: string): Icd9Code | null {
  const v = raw.trim().toUpperCase();
  return BY_CODE.get(v) ?? BY_CODE.get(uciForm(v)) ?? null;
}

/** One line describing what the API will receive, e.g. "ICD-9 428 · Heart failure". */
export function describeCode(raw: string): string | null {
  const v = raw.trim().toUpperCase();
  switch (codeSystem(v)) {
    case "icd9": {
      const e = icd9Entry(v);
      return e ? `ICD-9 ${v} · ${e.name}` : `ICD-9 ${v} (not in the training data's code list)`;
    }
    case "icd10":
      return `ICD-10 ${v} · ${ICD10_NOTE}`;
    default:
      return null;
  }
}
