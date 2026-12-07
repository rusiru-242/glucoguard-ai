import { zodResolver } from "@hookform/resolvers/zod";
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  Calculator,
  Check,
  CheckCircle2,
  ChevronDown,
  CircleSlash,
  Eraser,
  FileInput,
  Loader2,
  Send,
} from "lucide-react";
import { useMemo, useState } from "react";
import { FormProvider, useForm, useWatch, type Resolver } from "react-hook-form";
import { useNavigate } from "react-router";
import { usePredictCombined } from "@/api/hooks";
import { FieldInput } from "@/components/FieldInput";
import { ModulePreview } from "@/components/ModulePreview";
import { ProblemAlert } from "@/components/ProblemAlert";
import { DEMO_TEXT } from "@/components/ResearchBanner";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input, Label } from "@/components/ui/input";
import { derivedRows, FORM_META } from "@/lib/derived";
import {
  FIELD_BY_ID,
  FORM_FIELDS,
  REQUIREMENTS,
  SECTIONS,
  type FieldDef,
  type ModuleCode,
  type SectionKey,
} from "@/lib/fields";
import {
  EXAMPLES,
  emptyValues,
  fromCombinedInput,
  isProvided,
  medicationChangeForced,
  PATIENT_ID,
  toCombinedInput,
  type FormValues,
} from "@/lib/payload";
import { previewModules, type ModulePreview as Preview } from "@/lib/routing";
import { cn } from "@/lib/utils";
import { formSchema, fromKey, toKey, type FormShape } from "@/lib/validation";
import { useAssessment } from "@/state/assessment";

const toForm = (v: FormValues): FormShape =>
  Object.fromEntries(Object.entries(v).map(([k, x]) => [k === PATIENT_ID ? k : toKey(k), x]));
const fromForm = (v: FormShape): FormValues =>
  Object.fromEntries(
    Object.entries(v).map(([k, x]) => [k === PATIENT_ID ? k : fromKey(k), x ?? ""]),
  );

/** "Needed for A" / "Needed for B (kidney, eye)" labels from the parsed requirements. */
function needLabel(fieldId: string): string | null {
  const parts: string[] = [];
  for (const m of ["A", "B", "C"] as ModuleCode[]) {
    const reqs = REQUIREMENTS.filter(
      (r) => r.module === m && r.alternatives.some((a) => a.includes(fieldId)),
    );
    if (!reqs.length) continue;
    const scope = [...new Set(reqs.flatMap((r) => r.scope))];
    const alt = reqs.some((r) => r.alternatives.length > 1);
    parts.push(
      `${m}${scope.length ? ` (${scope.join(", ")})` : ""}${alt ? " – or an alternative" : ""}`,
    );
  }
  if (parts.length) return `Needed for ${parts.join("; ")}`;
  if (FORM_META.routing.includes(fieldId) || FORM_META.eligibility.includes(fieldId))
    return "Decides which modules apply";
  return null;
}
const isCore = (fieldId: string) =>
  REQUIREMENTS.some((r) => r.alternatives.some((a) => a.includes(fieldId)));

const STEPS = [...SECTIONS.map((s) => s.key), "review"] as const;
const PRIMARY_DIAGNOSIS = ["diag_1", "diag_1_icd10", "diag_1_group"].map(
  (n) => `hospital_encounter.${n}`,
);

/** Missing core requirements (of modules that will run) per section, for the step badges. */
function missingBySection(previews: Preview[]): Record<string, number> {
  const out: Record<string, number> = {};
  for (const p of previews) {
    if (!p.willRun) continue;
    for (const m of p.missing) {
      const sections = new Set(m.ids.map((id) => FIELD_BY_ID[id]?.section ?? id.split(".")[0]!));
      for (const s of sections) out[s] = (out[s] ?? 0) + 1;
    }
  }
  return out;
}

export function AssessPage() {
  const assessment = useAssessment();
  const navigate = useNavigate();
  const predict = usePredictCombined();
  const [step, setStep] = useState(0);
  const methods = useForm<FormShape>({
    defaultValues: toForm(assessment.values),
    // the schema is a string record built at runtime from the API fields
    resolver: zodResolver(formSchema) as unknown as Resolver<FormShape>,
    mode: "onBlur",
  });
  const watched = useWatch({ control: methods.control }) as FormShape;
  const values = useMemo(() => fromForm({ ...toForm(emptyValues()), ...watched }), [watched]);
  const previews = useMemo(() => previewModules(values), [values]);
  const missing = useMemo(() => missingBySection(previews), [previews]);
  const needs = useMemo(
    () =>
      Object.fromEntries(
        SECTIONS.flatMap((s) => FORM_FIELDS[s.key]).map((f) => [f.id, needLabel(f.id)]),
      ),
    [],
  );

  const current = STEPS[step]!;
  const section = SECTIONS.find((s) => s.key === current);

  const loadExample = (body: Record<string, unknown>) => {
    const v = fromCombinedInput(body);
    methods.reset(toForm(v));
    assessment.setValues(v);
    setStep(0);
  };
  const clearAll = () => {
    methods.reset(toForm(emptyValues()));
    assessment.clear();
    setStep(0);
  };

  const next = async () => {
    const keys = section ? FORM_FIELDS[section.key].map((f) => toKey(f.id)) : [];
    if (step === 0) keys.push(PATIENT_ID);
    const ok = await methods.trigger(keys);
    if (ok) {
      assessment.setValues(values);
      setStep((s) => Math.min(s + 1, STEPS.length - 1));
    }
  };

  const onSubmit = methods.handleSubmit((data) => {
    const v = fromForm(data);
    assessment.setValues(v);
    const body = toCombinedInput(v);
    predict.mutate(body, {
      onSuccess: (result) => {
        assessment.setReport(body, result);
        navigate("/report");
      },
    });
  });

  return (
    <div className="space-y-6">
      <header className="space-y-4 rounded-2xl border border-outline-variant bg-surface p-6 shadow-soft">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="space-y-2">
            <h1 className="text-headline-md text-fg md:text-headline-lg">Individual assessment</h1>
            <p className="max-w-3xl text-body-md text-muted">
              Each section starts with the fields the modules need (marked{" "}
              <span className="text-critical">*</span>): without them a module returns “insufficient
              data”. “More details” improve accuracy. Values such as BMI are computed from your
              answers and shown read-only. Values stay in this browser tab’s memory only.
            </p>
          </div>
          <span
            className="rounded-full bg-primary-container px-3 py-1 text-label-md text-on-primary-container tabular-nums"
            data-testid="step-counter"
          >
            Step {step + 1} of {STEPS.length}
          </span>
        </div>
        <div
          className="flex flex-wrap items-center gap-2 border-t border-outline-variant pt-4"
          role="group"
          aria-label="Load an example patient"
        >
          <span className="text-label-md text-muted">Load an example:</span>
          {EXAMPLES.map((e) => (
            <button
              key={e.key}
              type="button"
              onClick={() => loadExample(e.body)}
              title={e.description}
              className="inline-flex items-center gap-1.5 rounded-full border border-primary/30 bg-surface-muted px-3 py-1.5 text-label-md text-primary transition-colors duration-150 ease-out hover:bg-primary-container [&_svg]:size-3.5"
            >
              <FileInput aria-hidden /> {e.label}
            </button>
          ))}
          <Button type="button" variant="ghost" size="sm" onClick={clearAll}>
            <Eraser aria-hidden /> Clear
          </Button>
        </div>
      </header>

      <FormProvider {...methods}>
        <form
          onSubmit={onSubmit}
          noValidate
          className="grid items-start gap-gutter-lg lg:grid-cols-[minmax(0,1fr)_18rem] xl:grid-cols-[13rem_minmax(0,1fr)_18rem]"
        >
          <nav
            aria-label="Form steps"
            className="rounded-2xl border border-outline-variant bg-surface p-3 shadow-soft lg:col-span-2 xl:sticky xl:top-4 xl:col-span-1"
          >
            <ol className="flex flex-wrap gap-1 xl:flex-col">
              {STEPS.map((s, i) => {
                const title = s === "review" ? "Review" : SECTIONS.find((x) => x.key === s)!.title;
                const gaps = s === "review" ? 0 : (missing[s] ?? 0);
                const done = i < step;
                const active = i === step;
                return (
                  <li key={s}>
                    <button
                      type="button"
                      onClick={() => setStep(i)}
                      aria-current={active ? "step" : undefined}
                      className={cn(
                        "flex w-full items-center gap-2.5 rounded-xl px-2.5 py-2 text-left transition-colors duration-150 ease-out",
                        active
                          ? "bg-primary-container text-on-primary-container"
                          : "text-fg hover:bg-surface-muted",
                      )}
                    >
                      <span
                        className={cn(
                          "flex size-7 shrink-0 items-center justify-center rounded-full border text-label-md tabular-nums",
                          active
                            ? "border-primary bg-primary text-primary-fg"
                            : done
                              ? "border-primary bg-surface text-primary"
                              : "border-border bg-surface text-muted",
                        )}
                      >
                        {done ? (
                          <>
                            <Check className="size-4" aria-hidden />
                            <span className="sr-only">{i + 1}.</span>
                          </>
                        ) : (
                          <>
                            {i + 1}
                            <span className="sr-only">.</span>
                          </>
                        )}
                      </span>
                      <span className="min-w-0">
                        <span className="block text-label-lg">{title}</span>
                        {gaps ? (
                          <span
                            className="block text-label-sm text-warning"
                            data-testid={`step-missing-${s}`}
                          >
                            · {gaps} missing
                          </span>
                        ) : active ? (
                          <span className="block text-label-sm text-on-primary-container">
                            In progress
                          </span>
                        ) : done ? (
                          <span className="block text-label-sm text-muted">Visited</span>
                        ) : null}
                      </span>
                    </button>
                  </li>
                );
              })}
            </ol>
          </nav>

          <div className="min-w-0 space-y-4">
            <Alert tone="warning" title={DEMO_TEXT}>
              Use the fictional examples above or made-up values. This site is public.
            </Alert>

            <Card>
              <CardContent className="space-y-6 pt-6">
                {section ? (
                  <SectionForm
                    sectionKey={section.key}
                    title={section.title}
                    description={section.description}
                    values={values}
                    needs={needs}
                    register={methods.register}
                  />
                ) : (
                  <Review values={values} previews={previews} />
                )}
              </CardContent>
            </Card>

            {predict.isError ? <ProblemAlert error={predict.error} /> : null}
            {Object.keys(methods.formState.errors).length && current === "review" ? (
              <p className="text-sm text-critical" role="alert">
                Some values are out of range. Check the highlighted fields.
              </p>
            ) : null}

            <div className="flex flex-wrap justify-between gap-2 rounded-2xl border border-outline-variant bg-surface p-3 shadow-soft">
              <Button
                type="button"
                variant="outline"
                onClick={() => setStep((s) => Math.max(0, s - 1))}
                disabled={step === 0}
              >
                <ArrowLeft aria-hidden /> Back
              </Button>
              {current === "review" ? (
                <Button type="submit" disabled={predict.isPending}>
                  {predict.isPending ? (
                    <Loader2 className="animate-spin" aria-hidden />
                  ) : (
                    <Send aria-hidden />
                  )}
                  Get report
                </Button>
              ) : (
                <Button type="button" onClick={next}>
                  Next <ArrowRight aria-hidden />
                </Button>
              )}
            </div>
          </div>

          <aside className="lg:sticky lg:top-4 lg:self-start">
            <Card>
              <CardContent className="pt-6">
                <ModulePreview previews={previews} />
              </CardContent>
            </Card>
          </aside>
        </form>
      </FormProvider>
    </div>
  );
}

function SectionForm({
  sectionKey,
  title,
  description,
  values,
  needs,
  register,
}: {
  sectionKey: SectionKey;
  title: string;
  description: string;
  values: FormValues;
  needs: Record<string, string | null>;
  register: ReturnType<typeof useForm<FormShape>>["register"];
}) {
  const fields = FORM_FIELDS[sectionKey];
  const required = fields.filter((f) => f.form === "required");
  const more = fields.filter((f) => f.form === "more");
  const meds = fields.filter((f) => f.form === "medication");
  const derived = derivedRows(sectionKey, values);
  const entered = (list: FieldDef[]) => list.filter((f) => isProvided(values[f.id])).length;
  const medsChanged = meds.filter((f) => values[f.id] !== FORM_META.medication_default).length;
  const forced = sectionKey === "hospital_encounter" && medicationChangeForced(values);

  const input = (f: FieldDef) => (
    <FieldInput
      key={f.id}
      field={f}
      need={needs[f.id] ?? null}
      required={isCore(f.id)}
      note={
        f.id === "hospital_encounter.medication_changed" && forced
          ? "Sent as “yes”: a drug in the medication list was increased or decreased."
          : undefined
      }
    />
  );
  const primaryDiagnosis = required.filter((f) => PRIMARY_DIAGNOSIS.includes(f.id));
  const otherRequired = required.filter((f) => !PRIMARY_DIAGNOSIS.includes(f.id));

  return (
    <>
      <div>
        <h2 className="text-headline-sm text-fg">{title}</h2>
        <p className="text-body-md text-muted">{description}</p>
      </div>
      {sectionKey === "demographics" ? (
        <div className="space-y-1.5">
          <Label htmlFor={PATIENT_ID}>Patient ID (pseudonymous, optional)</Label>
          <Input id={PATIENT_ID} autoComplete="off" {...register(PATIENT_ID)} />
          <p className="text-xs text-muted">
            Never a name or record number. It is stored with the result.
          </p>
        </div>
      ) : null}

      <section aria-labelledby={`${sectionKey}-required-h`} className="space-y-3">
        <h3 id={`${sectionKey}-required-h`} className="text-title-md">
          Required{" "}
          <span className="text-body-sm font-normal text-muted">
            (<span className="text-critical">*</span> = needed by a module; without it that module
            returns “insufficient data”)
          </span>
        </h3>
        {otherRequired.length ? (
          <div className="grid gap-x-6 gap-y-4 md:grid-cols-2">{otherRequired.map(input)}</div>
        ) : (
          <p className="text-body-md text-muted">Nothing required in this section.</p>
        )}
        {primaryDiagnosis.length ? (
          <fieldset className="rounded-xl border border-border p-4">
            <legend className="px-1 text-label-lg">
              Primary diagnosis <span className="text-critical">*</span>{" "}
              <span className="font-normal text-muted">— give one of the three</span>
            </legend>
            <div className="grid gap-x-6 gap-y-4 md:grid-cols-3">{primaryDiagnosis.map(input)}</div>
          </fieldset>
        ) : null}
      </section>

      {derived.length ? (
        <section
          aria-labelledby={`${sectionKey}-derived-h`}
          className="space-y-2"
          data-testid={`derived-${sectionKey}`}
        >
          <h3 id={`${sectionKey}-derived-h`} className="text-title-md">
            Computed from your answers{" "}
            <span className="text-body-sm font-normal text-muted">(read-only)</span>
          </h3>
          <dl className="flex flex-wrap gap-2 text-body-sm">
            {derived.map((d) => (
              <div
                key={d.id}
                data-testid={`derived-${d.id}`}
                className="inline-flex flex-wrap items-center gap-x-1.5 rounded-full bg-primary-container px-3 py-1.5 text-on-primary-container"
              >
                <Calculator className="size-3.5 shrink-0" aria-hidden />
                <dt>{d.label}:</dt>
                <dd>
                  <span className="font-semibold tabular-nums">{d.value ?? "—"}</span>
                  <span className="ml-1.5 text-label-sm">{d.note}</span>
                </dd>
              </div>
            ))}
          </dl>
        </section>
      ) : null}

      {more.length ? (
        <details
          className="group rounded-xl border border-outline-variant bg-surface-muted"
          data-testid="more-details"
        >
          <summary className="flex cursor-pointer list-none items-center justify-between gap-2 px-4 py-3 text-label-lg [&::-webkit-details-marker]:hidden">
            <span>
              More details — improves accuracy{" "}
              <span className="font-normal text-muted">
                ({entered(more)} of {more.length} entered)
              </span>
            </span>
            <ChevronDown
              className="size-4 shrink-0 text-primary transition-transform duration-150 group-open:rotate-180"
              aria-hidden
            />
          </summary>
          <div className="grid gap-x-6 gap-y-4 border-t border-outline-variant bg-surface p-4 md:grid-cols-2">
            {more.map(input)}
          </div>
        </details>
      ) : null}

      {meds.length ? (
        <details
          className="group rounded-xl border border-outline-variant bg-surface-muted"
          data-testid="medication-list"
        >
          <summary className="flex cursor-pointer list-none items-center justify-between gap-2 px-4 py-3 text-label-lg [&::-webkit-details-marker]:hidden">
            <span>
              Diabetes medications (optional){" "}
              <span className="font-normal text-muted">
                ({medsChanged ? `${medsChanged} not “No”` : "all “No”"})
              </span>
            </span>
            <ChevronDown
              className="size-4 shrink-0 text-primary transition-transform duration-150 group-open:rotate-180"
              aria-hidden
            />
          </summary>
          <div className="space-y-3 border-t border-outline-variant bg-surface p-4">
            <p className="text-body-sm text-muted">
              Status of each diabetes drug during the stay: No (not prescribed), Steady, Up (dose
              increased) or Down (dose decreased). The model uses insulin, metformin and the counts
              of drugs used, increased and decreased.
            </p>
            <div className="grid gap-x-6 gap-y-3 sm:grid-cols-2 md:grid-cols-3">
              {meds.map(input)}
            </div>
          </div>
        </details>
      ) : null}
    </>
  );
}

function Checklist({ previews }: { previews: Preview[] }) {
  return (
    <section aria-labelledby="checklist-h" className="space-y-2">
      <h3 id="checklist-h" className="text-title-md">
        Before you submit
      </h3>
      <ul className="space-y-2">
        {previews.map((p) => {
          const gaps = p.willRun && p.missing.length > 0;
          const Icon = !p.willRun ? CircleSlash : gaps ? AlertTriangle : CheckCircle2;
          const tone = !p.willRun ? "text-neutral" : gaps ? "text-warning" : "text-ok";
          return (
            <li
              key={p.module}
              className={cn(
                "rounded-xl border p-3 text-body-md",
                !p.willRun
                  ? "border-transparent bg-neutral-bg"
                  : gaps
                    ? "border-warning-border bg-warning-bg"
                    : "border-transparent bg-secondary-container",
              )}
              data-testid={`checklist-${p.module}`}
              data-state={!p.willRun ? "not-applicable" : gaps ? "missing" : "ready"}
            >
              <p className="flex items-center gap-2 font-semibold">
                <Icon className={`size-4 ${tone}`} aria-hidden />
                Module {p.module} · {p.title}:{" "}
                <span className={tone}>
                  {!p.willRun ? "will not run" : gaps ? "missing required fields" : "will run"}
                </span>
              </p>
              {!p.willRun ? <p className="mt-1 text-xs text-muted">{p.reason}</p> : null}
              {gaps ? (
                <>
                  <p className="mt-1">Missing: {p.missing.map((m) => m.label).join("; ")}</p>
                  <p className="mt-1 text-xs text-muted">
                    {p.module === "B"
                      ? "The complications that need these fields will return “insufficient data”."
                      : "This module will return “insufficient data” unless they are entered."}
                  </p>
                </>
              ) : null}
            </li>
          );
        })}
      </ul>
    </section>
  );
}

function Review({ values, previews }: { values: FormValues; previews: Preview[] }) {
  return (
    <div className="space-y-4">
      <h2 className="text-headline-sm text-fg">Review</h2>
      <Checklist previews={previews} />
      {SECTIONS.map((s) => {
        const rows = FORM_FIELDS[s.key].filter(
          (f) =>
            isProvided(values[f.id]) &&
            !(f.form === "medication" && values[f.id] === FORM_META.medication_default),
        );
        return (
          <div key={s.key}>
            <h3 className="text-label-lg text-primary">{s.title}</h3>
            {rows.length ? (
              <dl className="mt-1 grid grid-cols-[minmax(0,1fr)_minmax(0,1fr)] gap-x-4 gap-y-0.5 text-body-md">
                {rows.map((f) => {
                  const raw = values[f.id]!;
                  const shown =
                    f.kind === "boolean"
                      ? raw === "true"
                        ? "Yes"
                        : "No"
                      : (f.options.find((o) => o.value === raw)?.label ?? raw);
                  return (
                    <div key={f.id} className="contents">
                      <dt className="text-muted">{f.label}</dt>
                      <dd>
                        {shown}
                        {f.unit ? ` ${f.unit}` : ""}
                      </dd>
                    </div>
                  );
                })}
              </dl>
            ) : (
              <p className="text-sm text-muted">Nothing entered.</p>
            )}
          </div>
        );
      })}
    </div>
  );
}
