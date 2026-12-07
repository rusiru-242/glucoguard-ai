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
  FlaskConical,
  Loader2,
  Send,
} from "lucide-react";
import { useMemo, useState } from "react";
import { FormProvider, useForm, useWatch, type Resolver } from "react-hook-form";
import { useNavigate } from "react-router";
import { usePredictCombined } from "@/api/hooks";
import { DiagnosisInput, FieldInput } from "@/components/FieldInput";
import { ProvidedList } from "@/components/ProvidedList";
import { ModulePreview } from "@/components/ModulePreview";
import { ProblemAlert } from "@/components/ProblemAlert";
import { DEMO_TEXT } from "@/components/ResearchBanner";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input, Label } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { autoRow, FORM_META } from "@/lib/derived";
import { FIELD_BY_ID, MEDICATION_FIELDS, REQUIREMENTS, type ModuleCode } from "@/lib/fields";
import { ICD9_CODES } from "@/lib/icd9";
import {
  INPUT_ORDER,
  isVisible,
  STEP_OF_INPUT,
  STEPS as LAYOUT_STEPS,
  type LayoutItem,
  type LayoutStep,
} from "@/lib/layout";
import {
  EXAMPLES,
  emptyValues,
  medicationChangeForced,
  PATIENT_ID,
  toCombinedInput,
  type FormValues,
} from "@/lib/payload";
import { previewModules, type ModulePreview as Preview } from "@/lib/routing";
import { cn } from "@/lib/utils";
import { formSchema, fromKey, toKey, type FormShape } from "@/lib/validation";
import { useAssessment } from "@/state/assessment";

/** Patient ID and the step switches keep their own keys; field ids contain a dot. */
const toForm = (v: FormValues): FormShape =>
  Object.fromEntries(Object.entries(v).map(([k, x]) => [k.includes(".") ? toKey(k) : k, x]));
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
const NEEDS: Record<string, string | null> = Object.fromEntries(
  INPUT_ORDER.map((id) => [id, needLabel(id)]),
);

const STEP_KEYS = [...LAYOUT_STEPS.map((s) => s.key), "review"] as const;

/** Missing core requirements (of modules that will run) per step, for the step badges. */
function missingByStep(previews: Preview[]): Record<string, number> {
  const out: Record<string, number> = {};
  for (const p of previews) {
    if (!p.willRun) continue;
    for (const m of p.missing) {
      const steps = new Set(m.ids.map((id) => STEP_OF_INPUT[id]).filter(Boolean) as string[]);
      for (const s of steps) out[s] = (out[s] ?? 0) + 1;
    }
  }
  return out;
}

/** Inputs (RHF keys) of a step that are shown now: validated before moving on. */
function stepKeys(step: LayoutStep, values: FormValues, research: boolean): string[] {
  return step.groups
    .flatMap((g) => g.items)
    .filter((it) => isVisible(it, values, research))
    .flatMap((it) =>
      it.kind === "patient_id"
        ? [PATIENT_ID]
        : it.kind === "field" || it.kind === "diagnosis"
          ? [toKey(it.id)]
          : it.kind === "medications"
            ? MEDICATION_FIELDS.map((f) => toKey(f.id))
            : [],
    );
}

export function AssessPage() {
  const assessment = useAssessment();
  const research = assessment.researchView;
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
  const previews = useMemo(() => previewModules(values, research), [values, research]);
  const missing = useMemo(() => missingByStep(previews), [previews]);

  const current = STEP_KEYS[step]!;
  const layoutStep = LAYOUT_STEPS.find((s) => s.key === current);

  const loadExample = (v: FormValues) => {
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
    const keys = layoutStep ? stepKeys(layoutStep, values, research) : [];
    const ok = await methods.trigger(keys);
    if (ok) {
      assessment.setValues(values);
      setStep((s) => Math.min(s + 1, STEP_KEYS.length - 1));
    }
  };

  const onSubmit = methods.handleSubmit((data) => {
    const v = fromForm(data);
    assessment.setValues(v);
    const body = toCombinedInput(v, research);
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
              Fields marked <span className="text-critical">*</span> are needed by a module: without
              them that module returns “insufficient data”. The other fields improve accuracy.
              Values such as BMI are computed from your answers and shown read-only. Values stay in
              this browser tab’s memory only.
            </p>
          </div>
          <span
            className="rounded-full bg-primary-container px-3 py-1 text-label-md text-on-primary-container tabular-nums"
            data-testid="step-counter"
          >
            Step {step + 1} of {STEP_KEYS.length}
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
              onClick={() => loadExample(e.values)}
              title={e.description}
              className="inline-flex items-center gap-1.5 rounded-full border border-primary/30 bg-surface-muted px-3 py-1.5 text-label-md text-primary transition-colors duration-150 ease-out hover:bg-primary-container [&_svg]:size-3.5"
            >
              <FileInput aria-hidden /> {e.label}
            </button>
          ))}
          <Button type="button" variant="ghost" size="sm" onClick={clearAll}>
            <Eraser aria-hidden /> Clear
          </Button>
          <label
            className="ml-auto flex items-center gap-2 text-label-lg"
            htmlFor="form-research-toggle"
          >
            <Switch
              id="form-research-toggle"
              checked={research}
              onCheckedChange={assessment.setResearchView}
              aria-describedby="form-research-hint"
            />
            <FlaskConical className="size-4 text-primary" aria-hidden /> Research view
          </label>
          <p id="form-research-hint" className="w-full text-body-sm text-muted">
            Research view also asks for inputs used only by research or exploratory models (BUN,
            history of cardiovascular disease) and adds those models to the report.
          </p>
        </div>
      </header>

      <FormProvider {...methods}>
        <form
          onSubmit={onSubmit}
          noValidate
          className="grid items-start gap-gutter-lg lg:grid-cols-[minmax(0,1fr)_18rem] xl:grid-cols-[14rem_minmax(0,1fr)_18rem]"
        >
          <nav
            aria-label="Form steps"
            className="rounded-2xl border border-outline-variant bg-surface p-3 shadow-soft lg:col-span-2 xl:sticky xl:top-4 xl:col-span-1"
          >
            <ol className="grid gap-1 sm:grid-cols-2 md:grid-cols-4 xl:grid-cols-1">
              {STEP_KEYS.map((s, i) => {
                const title =
                  s === "review" ? "Review" : LAYOUT_STEPS.find((x) => x.key === s)!.title;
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
                {layoutStep ? (
                  <StepForm
                    step={layoutStep}
                    values={values}
                    research={research}
                    register={methods.register}
                    setToggle={(key, on) =>
                      methods.setValue(key, on ? "true" : "", { shouldDirty: true })
                    }
                  />
                ) : (
                  <Review values={values} previews={previews} research={research} />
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

function AutoValue({ item, values }: { item: LayoutItem; values: FormValues }) {
  const row = autoRow(item.id, values);
  if (!row) return null;
  return (
    <div
      className="flex flex-col justify-center gap-0.5 rounded-xl bg-primary-container px-3 py-2.5 text-on-primary-container"
      data-testid={`derived-${item.id}`}
    >
      <p className="flex items-center gap-1.5 text-label-lg">
        <Calculator className="size-3.5 shrink-0" aria-hidden />
        {row.label}
        {row.unit ? ` (${row.unit})` : ""}
        <span className="font-normal">(computed)</span>
      </p>
      <p className="text-body-md">
        <span className="font-semibold tabular-nums">{row.value ?? "—"}</span>
        <span className="ml-1.5 text-label-sm">{row.note}</span>
      </p>
    </div>
  );
}

function MedicationList({ values }: { values: FormValues }) {
  const changed = MEDICATION_FIELDS.filter(
    (f) => values[f.id] !== FORM_META.medication_default,
  ).length;
  return (
    <details
      className="group rounded-xl border border-outline-variant bg-surface-muted md:col-span-2"
      data-testid="medication-list"
    >
      <summary className="flex cursor-pointer list-none items-center justify-between gap-2 px-4 py-3 text-label-lg [&::-webkit-details-marker]:hidden">
        <span>
          Individual diabetes drugs{" "}
          <span className="font-normal text-muted">
            ({changed ? `${changed} not “No”` : "all “No”"})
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
          increased) or Down (dose decreased). The model uses insulin, metformin and the counts of
          drugs used, increased and decreased.
        </p>
        <div className="grid gap-x-6 gap-y-3 sm:grid-cols-2 md:grid-cols-3">
          {MEDICATION_FIELDS.map((f) => (
            <FieldInput key={f.id} field={f} need={null} />
          ))}
        </div>
      </div>
    </details>
  );
}

function StepForm({
  step,
  values,
  research,
  register,
  setToggle,
}: {
  step: LayoutStep;
  values: FormValues;
  research: boolean;
  register: ReturnType<typeof useForm<FormShape>>["register"];
  setToggle: (key: string, on: boolean) => void;
}) {
  const forced = medicationChangeForced(values);
  const on = !step.toggle || values[step.toggle.key] === "true";

  const item = (it: LayoutItem) => {
    if (!isVisible(it, values, research)) return null;
    switch (it.kind) {
      case "patient_id":
        return (
          <div key={it.id} className="space-y-1.5">
            <Label htmlFor={PATIENT_ID}>Patient ID (pseudonymous, optional)</Label>
            <Input
              id={PATIENT_ID}
              autoComplete="off"
              aria-describedby="patient-id-hint"
              {...register(PATIENT_ID)}
            />
            <p id="patient-id-hint" className="text-body-sm text-muted">
              Never a name or record number. It is stored with the result.
            </p>
          </div>
        );
      case "auto":
        return <AutoValue key={`auto-${it.id}`} item={it} values={values} />;
      case "diagnosis":
        return (
          <DiagnosisInput
            key={it.id}
            field={FIELD_BY_ID[it.id]!}
            need={NEEDS[it.id] ?? null}
            required={it.required}
          />
        );
      case "medications":
        return <MedicationList key="medications" values={values} />;
      default:
        return (
          <FieldInput
            key={it.id}
            field={FIELD_BY_ID[it.id]!}
            need={NEEDS[it.id] ?? null}
            required={it.required}
            research={it.research}
            note={
              it.id === "hospital_encounter.medication_changed" && forced
                ? "Sent as “yes”: a drug in the medication list was increased or decreased."
                : undefined
            }
          />
        );
    }
  };

  return (
    <>
      <div>
        <h2 className="text-headline-sm text-fg">{step.title}</h2>
        <p className="text-body-md text-muted">{step.description}</p>
      </div>
      {step.toggle ? (
        <label
          htmlFor={`toggle-${step.toggle.key}`}
          className="flex items-center gap-3 rounded-xl border border-outline-variant bg-surface-muted p-4 text-label-lg"
        >
          <Switch
            id={`toggle-${step.toggle.key}`}
            checked={on}
            onCheckedChange={(v) => setToggle(step.toggle!.key, v)}
            aria-describedby={`toggle-${step.toggle.key}-hint`}
          />
          <span>
            {step.toggle.label}
            <span
              id={`toggle-${step.toggle.key}-hint`}
              className="block text-body-sm font-normal text-muted"
            >
              {on
                ? "Module C (30-day readmission) runs with the details below."
                : "Off: no hospital encounter is sent and Module C does not run."}
            </span>
          </span>
        </label>
      ) : null}
      {on
        ? step.groups.map((g) => {
            const items = g.items.map(item).filter(Boolean);
            if (!items.length) return null;
            const grid = <div className="grid gap-x-6 gap-y-4 md:grid-cols-2">{items}</div>;
            return g.title ? (
              <section
                key={g.key}
                aria-labelledby={`group-${g.key}-h`}
                className="space-y-3 border-t border-outline-variant pt-4 first-of-type:border-t-0 first-of-type:pt-0"
              >
                <h3 id={`group-${g.key}-h`} className="text-title-md text-fg">
                  {g.title}
                </h3>
                {grid}
              </section>
            ) : (
              <div key={g.key || "main"}>{grid}</div>
            );
          })
        : null}
      {step.groups.some((g) => g.items.some((it) => it.kind === "diagnosis")) && on ? (
        <datalist id="icd9-codes">
          {ICD9_CODES.map((c) => (
            <option key={c.code} value={c.code}>
              {c.name}
            </option>
          ))}
        </datalist>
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

function Review({
  values,
  previews,
  research,
}: {
  values: FormValues;
  previews: Preview[];
  research: boolean;
}) {
  return (
    <div className="space-y-4">
      <h2 className="text-headline-sm text-fg">Review</h2>
      <Checklist previews={previews} />
      <ProvidedList values={values} research={research} />
    </div>
  );
}
