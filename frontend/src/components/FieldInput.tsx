import { useFormContext } from "react-hook-form";
import { Input, Label, Select } from "@/components/ui/input";
import type { FieldDef } from "@/lib/fields";
import { toKey } from "@/lib/validation";

function rangeText(f: FieldDef): string | null {
  if (f.min === null && f.max === null) return null;
  const unit = f.unit ? ` ${f.unit}` : "";
  return `Valid range ${f.min ?? "…"}–${f.max ?? "…"}${unit}`;
}

export function FieldInput({ field, need }: { field: FieldDef; need: string | null }) {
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
    ...register(key),
  };
  return (
    <div className="space-y-1.5">
      <div className="flex flex-wrap items-baseline justify-between gap-x-2">
        <Label htmlFor={key}>
          {field.label}
          {field.unit ? <span className="font-normal text-muted"> ({field.unit})</span> : null}
        </Label>
        <span
          className={need ? "text-xs font-semibold text-primary" : "text-xs text-muted"}
          data-testid={`need-${field.id}`}
        >
          {need ?? "Optional"}
        </span>
      </div>
      {field.kind === "boolean" ? (
        <Select {...common}>
          <option value="">Not provided</option>
          <option value="true">Yes</option>
          <option value="false">No</option>
        </Select>
      ) : field.kind === "enum" || field.kind === "coded" ? (
        <Select {...common}>
          <option value="">Not provided</option>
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
      <p id={hintId} className="text-xs text-muted">
        {[range, field.description && field.description !== field.label ? field.description : null]
          .filter(Boolean)
          .join(" · ") || "\u00a0"}
      </p>
      {err ? (
        <p id={errId} className="text-xs font-medium text-critical" role="alert">
          {err}
        </p>
      ) : null}
    </div>
  );
}
