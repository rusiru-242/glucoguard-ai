import { zodResolver } from "@hookform/resolvers/zod";
import { ArrowLeft, ArrowRight, Eraser, FileInput, Loader2, Send } from "lucide-react";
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
import { FIELDS, REQUIREMENTS, SECTIONS, type ModuleCode } from "@/lib/fields";
import {
  EXAMPLES,
  emptyValues,
  fromCombinedInput,
  PATIENT_ID,
  toCombinedInput,
  type FormValues,
} from "@/lib/payload";
import { previewModules } from "@/lib/routing";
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
  return parts.length ? `Needed for ${parts.join("; ")}` : null;
}

const STEPS = [...SECTIONS.map((s) => s.key), "review"] as const;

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
  const needs = useMemo(
    () =>
      Object.fromEntries(
        SECTIONS.flatMap((s) => FIELDS[s.key]).map((f) => [f.id, needLabel(f.id)]),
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
    const keys = section ? FIELDS[section.key].map((f) => toKey(f.id)) : [];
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

  const entered = (key: string) =>
    FIELDS[key as keyof typeof FIELDS]?.filter((f) => (values[f.id] ?? "").trim() !== "").length ??
    0;

  return (
    <div className="space-y-6">
      <header className="space-y-2">
        <h1 className="text-2xl font-bold">Individual assessment</h1>
        <p className="max-w-3xl text-muted">
          Enter what is known; every field is optional for the API. Fields marked “Needed for …” are
          required by a module — without them that module returns “insufficient data”. Values stay
          in this browser tab’s memory only.
        </p>
        <div
          className="flex flex-wrap items-center gap-2"
          role="group"
          aria-label="Load an example patient"
        >
          <span className="text-sm text-muted">Load an example:</span>
          {EXAMPLES.map((e) => (
            <Button
              key={e.key}
              type="button"
              variant="outline"
              size="sm"
              onClick={() => loadExample(e.body)}
              title={e.description}
            >
              <FileInput aria-hidden /> {e.label}
            </Button>
          ))}
          <Button type="button" variant="ghost" size="sm" onClick={clearAll}>
            <Eraser aria-hidden /> Clear
          </Button>
        </div>
      </header>

      <FormProvider {...methods}>
        <form onSubmit={onSubmit} noValidate className="grid gap-6 lg:grid-cols-[1fr_20rem]">
          <div className="space-y-4">
            <Alert tone="warning" title={DEMO_TEXT}>
              Use the fictional examples above or made-up values. This site is public.
            </Alert>
            <nav aria-label="Form steps">
              <ol className="flex flex-wrap gap-2">
                {STEPS.map((s, i) => {
                  const title =
                    s === "review" ? "Review" : SECTIONS.find((x) => x.key === s)!.title;
                  const count = s === "review" ? 0 : entered(s);
                  return (
                    <li key={s}>
                      <button
                        type="button"
                        onClick={() => setStep(i)}
                        aria-current={i === step ? "step" : undefined}
                        className={cn(
                          "rounded-full border px-3 py-1.5 text-sm",
                          i === step
                            ? "border-primary bg-primary text-primary-fg"
                            : "border-border bg-surface text-fg hover:bg-surface-muted",
                        )}
                      >
                        {i + 1}. {title}
                        {count ? <span className="ml-1">({count})</span> : null}
                      </button>
                    </li>
                  );
                })}
              </ol>
            </nav>

            <Card>
              <CardContent className="space-y-5 pt-5">
                {section ? (
                  <>
                    <div>
                      <h2 className="text-lg font-semibold">{section.title}</h2>
                      <p className="text-sm text-muted">{section.description}</p>
                    </div>
                    {section.key === "demographics" ? (
                      <div className="space-y-1.5">
                        <Label htmlFor={PATIENT_ID}>Patient ID (pseudonymous, optional)</Label>
                        <Input
                          id={PATIENT_ID}
                          autoComplete="off"
                          {...methods.register(PATIENT_ID)}
                        />
                        <p className="text-xs text-muted">
                          Never a name or record number. It is stored with the result.
                        </p>
                      </div>
                    ) : null}
                    <div className="grid gap-x-6 gap-y-4 md:grid-cols-2">
                      {FIELDS[section.key].map((f) => (
                        <FieldInput key={f.id} field={f} need={needs[f.id] ?? null} />
                      ))}
                    </div>
                  </>
                ) : (
                  <Review values={values} />
                )}
              </CardContent>
            </Card>

            {predict.isError ? <ProblemAlert error={predict.error} /> : null}
            {Object.keys(methods.formState.errors).length && current === "review" ? (
              <p className="text-sm text-critical" role="alert">
                Some values are out of range. Check the highlighted fields.
              </p>
            ) : null}

            <div className="flex flex-wrap justify-between gap-2">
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
              <CardContent className="pt-5">
                <ModulePreview previews={previews} />
              </CardContent>
            </Card>
          </aside>
        </form>
      </FormProvider>
    </div>
  );
}

function Review({ values }: { values: FormValues }) {
  return (
    <div className="space-y-4">
      <h2 className="text-lg font-semibold">Review</h2>
      {SECTIONS.map((s) => {
        const rows = FIELDS[s.key].filter((f) => (values[f.id] ?? "").trim() !== "");
        return (
          <div key={s.key}>
            <h3 className="text-sm font-semibold">{s.title}</h3>
            {rows.length ? (
              <dl className="mt-1 grid grid-cols-[minmax(0,1fr)_minmax(0,1fr)] gap-x-4 text-sm">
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
