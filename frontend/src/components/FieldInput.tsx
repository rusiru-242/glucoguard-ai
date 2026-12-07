import { FlaskConical } from "lucide-react";
import { useFormContext, useWatch } from "react-hook-form";
import { Input, Label, Select } from "@/components/ui/input";
import type { FieldDef } from "@/lib/fields";
import { describeCode } from "@/lib/icd9";
import { toKey } from "@/lib/validation";

function rangeText(f: FieldDef): string | null {
  if (f.min === null && f.max === null) return null;
  const unit = f.unit ? ` ${f.unit}` : "";
  return `Valid range ${f.min ?? "…"}–${f.max ?? "…"}${unit}`;
}

function FieldLabel({
  field,
  htmlFor,
  required,
  need,
  research,
}: {
  field: FieldDef;
  htmlFor: string;
  required: boolean;
  need: string | null;
  research?: boolean;
}) {
  return (
    <div className="flex flex-wrap items-baseline justify-between gap-x-2">
      <Label htmlFor={htmlFor}>
        {field.label}
        {field.unit ? <span className="font-normal text-muted"> ({field.unit})</span> : null}
        {required ? (
          <span className="ml-0.5 text-critical" aria-hidden>
            *
          </span>
        ) : null}
      </Label>
      {field.form === "medication" ? null : research ? (
        <span
          className="inline-flex items-center gap-1 text-label-sm text-primary"
          data-testid={`need-${field.id}`}
        >
          <FlaskConical className="size-3" aria-hidden /> Research view only
        </span>
      ) : (
        <span
          className={need ? "text-label-sm text-primary" : "text-label-sm text-muted"}
          data-testid={`need-${field.id}`}
        >
          {need ?? "Optional"}
        </span>
      )}
    </div>
  );
}

export function FieldInput({
  field,
  need,
  required = false,
  research = false,
  note,
}: {
  field: FieldDef;
  need: string | null;
  /** required now for a module that will run (configs/required_fields.yaml): marked with * */
  required?: boolean;
  /** asked only with Research view on */
  research?: boolean;
  /** extra line under the field, e.g. why a value is set automatically */
  note?: string;
}) {
  const {
    register,
    formState: { errors },
  } = useFormContext();
  const key = toKey(field.id);
  const err = errors[key]?.message as string | undefined;
  const hintId = `${key}-hint`;
  const errId = `${key}-err`;
  const range = rangeText(field);
  const describedBy = [hintId, err ? errId : null].filter(Boolean).join(" ");
  const common = {
    id: key,
    "aria-invalid": err ? true : undefined,
    "aria-describedby": describedBy,
    "aria-required": required || undefined,
    ...register(key),
  };
  return (
    <div className="space-y-1.5">
      <FieldLabel field={field} htmlFor={key} required={required} need={need} research={research} />
      {field.kind === "boolean" ? (
        <Select {...common}>
          <option value="">{required ? "Select…" : "Not provided"}</option>
          <option value="true">Yes</option>
          <option value="false">No</option>
        </Select>
      ) : field.kind === "enum" || field.kind === "coded" ? (
        <Select {...common}>
          {field.form === "medication" ? null : (
            <option value="">{required ? "Select…" : "Not provided"}</option>
          )}
          {field.options.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </Select>
      ) : (
        <Input
          {...common}
          inputMode={
            field.kind === "number" ? "decimal" : field.kind === "integer" ? "numeric" : "text"
          }
          autoComplete="off"
        />
      )}
      <p id={hintId} className="text-body-sm text-muted">
        {[range, field.description && field.description !== field.label ? field.description : null]
          .filter(Boolean)
          .join(" · ") || " "}
      </p>
      {note ? <p className="text-label-md text-primary">{note}</p> : null}
      {err ? (
        <p id={errId} className="text-label-md text-critical" role="alert">
          {err}
        </p>
      ) : null}
    </div>
  );
}

/**
 * Diagnosis slot: one searchable input (the browser filters the ICD-9 list by code or name).
 * An ICD-9 code is sent as diag_N, an ICD-10 code as diag_N_icd10; the line under the input says
 * which, with the official ICD-9 name.
 */
export function DiagnosisInput({
  field,
  need,
  required = false,
}: {
  field: FieldDef;
  need: string | null;
  required?: boolean;
}) {
  const {
    register,
    control,
    formState: { errors },
  } = useFormContext();
  const key = toKey(field.id);
  const value = (useWatch({ control, name: key }) as string | undefined) ?? "";
  const err = errors[key]?.message as string | undefined;
  const hintId = `${key}-hint`;
  const errId = `${key}-err`;
  const described = describeCode(value);
  return (
    <div className="space-y-1.5">
      <FieldLabel field={field} htmlFor={key} required={required} need={need} />
      <Input
        id={key}
        list="icd9-codes"
        autoComplete="off"
        spellCheck={false}
        placeholder="Code or name, e.g. 428 or heart failure"
        aria-invalid={err ? true : undefined}
        aria-required={required || undefined}
        aria-describedby={[hintId, err ? errId : null].filter(Boolean).join(" ")}
        {...register(key)}
      />
      <p id={hintId} className="text-body-sm text-muted" aria-live="polite">
        {described ?? "ICD-9 code from the list (search by code or name), or an ICD-10 code"}
      </p>
      {err ? (
        <p id={errId} className="text-label-md text-critical" role="alert">
          {err}
        </p>
      ) : null}
    </div>
  );
}
