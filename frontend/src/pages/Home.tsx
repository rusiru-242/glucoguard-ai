import {
  ArrowRight,
  CheckCircle2,
  CircleAlert,
  Hospital,
  Loader2,
  ScanSearch,
  ShieldCheck,
} from "lucide-react";
import { Link } from "react-router";
import { useModels, useReady } from "@/api/hooks";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ci, MODEL_TYPE } from "@/lib/format";
import { MODULE_INFO } from "@/lib/modules";

function ApiStatus() {
  const ready = useReady();
  const models = useModels();
  if (ready.isLoading) {
    return (
      <p className="flex items-center gap-2 text-sm text-muted">
        <Loader2 className="size-4 animate-spin" aria-hidden /> Checking the API…
      </p>
    );
  }
  const ok = ready.data?.ready === true;
  return (
    <div className="space-y-4">
      <p
        className={`inline-flex items-center gap-2 rounded-full px-3 py-1 text-label-md ${ok ? "bg-ok-bg text-on-primary-container" : "bg-critical-bg text-critical"}`}
        role="status"
      >
        {ok ? (
          <CheckCircle2 className="size-4" aria-hidden />
        ) : (
          <CircleAlert className="size-4" aria-hidden />
        )}
        {ok
          ? `API ready: ${Object.keys(ready.data?.models ?? {}).length} models loaded and verified.`
          : `API not ready${ready.data?.detail ? `: ${ready.data.detail}` : ready.error ? ": not reachable" : ""}.`}
      </p>
      {models.data ? (
        <div
          className="overflow-x-auto"
          tabIndex={0}
          role="region"
          aria-label="Models served by the API"
        >
          <table className="w-full text-body-sm tabular-nums">
            <caption className="sr-only">Models served by the API</caption>
            <thead>
              <tr className="text-left text-label-md text-muted">
                <th className="py-1 pr-4 font-medium">Model</th>
                <th className="py-1 pr-4 font-medium">Type</th>
                <th className="py-1 pr-4 font-medium">Role</th>
                <th className="py-1 font-medium">Test ROC-AUC (95% CI)</th>
              </tr>
            </thead>
            <tbody>
              {models.data.models.map((m) => {
                const test = m.test as Record<string, unknown> | null | undefined;
                const auc = test?.roc_auc as
                  { estimate: number; low: number; high: number } | undefined;
                return (
                  <tr key={m.id} className="border-t border-outline-variant">
                    <td className="py-2 pr-4">
                      <span className="rounded-md bg-surface-container px-1.5 py-0.5 font-mono text-mono-sm text-on-primary-container">
                        {m.id}
                      </span>
                    </td>
                    <td className="py-1.5 pr-4">
                      {MODEL_TYPE[m.model_type ?? ""] ?? m.model_type}
                    </td>
                    <td className="py-1.5 pr-4">{m.role}</td>
                    <td className="py-1.5">{auc ? ci(auc) : "—"}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : null}
    </div>
  );
}

const MODULE_ICON = { A: ScanSearch, B: ShieldCheck, C: Hospital } as const;

const STEPS = [
  {
    title: "Individual",
    text: "enter what you know in the assessment form. The preview shows which modules will run and which missing values would stop them.",
  },
  {
    title: "Report",
    text: "each module gets its own card with a status, the estimate, how the threshold was chosen and the factors behind it. Print or save it as a PDF.",
  },
  {
    title: "Batch",
    text: "download a template, fill one row per person, upload it, and download the results when the job is done.",
  },
  {
    title: "Model performance",
    text: "held-out test results, calibration and subgroup checks for every model.",
  },
];

/** Decorative drawing of the three modules (our own artwork, no external image). */
function HeroArt() {
  return (
    <svg viewBox="0 0 320 240" aria-hidden className="h-auto w-full max-w-sm" focusable="false">
      <rect x="8" y="8" width="304" height="224" rx="28" fill="var(--surface-container)" />
      <circle cx="252" cy="58" r="60" fill="var(--surface-container-high)" />
      <path
        d="M70 168 C 110 110, 150 190, 190 128 S 260 96, 276 118"
        fill="none"
        stroke="var(--secondary)"
        strokeWidth="3"
        strokeDasharray="2 8"
        strokeLinecap="round"
      />
      {[
        { x: 70, y: 168, l: "A" },
        { x: 168, y: 150, l: "B" },
        { x: 262, y: 108, l: "C" },
      ].map((n) => (
        <g key={n.l}>
          <circle
            cx={n.x}
            cy={n.y}
            r="24"
            fill="var(--surface)"
            stroke="var(--primary)"
            strokeWidth="2"
          />
          <text
            x={n.x}
            y={n.y + 6}
            textAnchor="middle"
            fontSize="17"
            fontWeight="700"
            fill="var(--primary)"
          >
            {n.l}
          </text>
        </g>
      ))}
      <path d="M118 36c11 14 19 25 19 36a19 19 0 0 1-38 0c0-11 8-22 19-36z" fill="var(--primary)" />
      <path
        d="M109 74a9 9 0 0 0 9 9"
        fill="none"
        stroke="var(--primary-fg)"
        strokeWidth="3"
        strokeLinecap="round"
      />
    </svg>
  );
}

export function HomePage() {
  return (
    <div className="space-y-section">
      <section className="grid items-center gap-8 rounded-2xl border border-outline-variant bg-surface p-6 shadow-soft md:grid-cols-[1.4fr_1fr] md:p-10">
        <div className="space-y-5">
          <p className="eyebrow">Detect → Protect → Predict</p>
          <h1 className="text-display-sm text-fg md:text-display-lg">
            GlucoGuard AI
            <span className="block text-primary">Three models, one report</span>
          </h1>
          <p className="max-w-2xl text-body-lg text-muted">
            A research prototype that brings three diabetes prediction models together: early
            detection for people without a diagnosis, complication risk for people with diabetes,
            and 30-day readmission after a hospital stay. It shows estimates with their uncertainty
            and the factors each model associated with them.
          </p>
          <div className="flex flex-wrap gap-3">
            <Button asChild size="lg">
              <Link to="/assess">
                Start an individual assessment <ArrowRight aria-hidden />
              </Link>
            </Button>
            <Button asChild variant="outline" size="lg">
              <Link to="/batch">Analyse a file (batch)</Link>
            </Button>
            <Button asChild variant="ghost" size="lg">
              <Link to="/about">Methods &amp; limitations</Link>
            </Button>
          </div>
        </div>
        <div className="hidden justify-center md:flex">
          <HeroArt />
        </div>
      </section>

      <section aria-labelledby="modules-h" className="space-y-6">
        <div className="flex items-center gap-4">
          <span className="h-px flex-1 bg-primary/20" aria-hidden />
          <h2 id="modules-h" className="text-label-lg tracking-wider text-primary uppercase">
            The three modules
          </h2>
          <span className="h-px flex-1 bg-primary/20" aria-hidden />
        </div>
        <div className="grid gap-gutter-lg md:grid-cols-3">
          {MODULE_INFO.map((m) => {
            const Icon = MODULE_ICON[m.code as keyof typeof MODULE_ICON] ?? ScanSearch;
            return (
              <Card key={m.code} className="flex flex-col">
                <CardHeader>
                  <div className="flex items-center justify-between gap-2">
                    <p className="eyebrow">
                      Module {m.code} · {m.step}
                    </p>
                    <span className="flex size-10 items-center justify-center rounded-xl bg-primary-container text-on-primary-container">
                      <Icon className="size-5" aria-hidden />
                    </span>
                  </div>
                  <CardTitle>{m.title}</CardTitle>
                  <CardDescription>{m.who}</CardDescription>
                </CardHeader>
                <CardContent className="flex flex-1 flex-col gap-4 text-body-md">
                  <p className="flex-1">{m.what}</p>
                  <p className="border-t border-outline-variant pt-3 text-body-sm text-muted">
                    {m.data}
                  </p>
                </CardContent>
              </Card>
            );
          })}
        </div>
      </section>

      <section aria-labelledby="how-h" className="grid items-start gap-gutter-lg md:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle as="h2" id="how-h">
              How to use it
            </CardTitle>
          </CardHeader>
          <CardContent>
            <ol className="space-y-4 text-body-md">
              {STEPS.map((step, i) => (
                <li key={step.title} className="flex gap-3">
                  <span
                    className="flex size-7 shrink-0 items-center justify-center rounded-full bg-primary text-label-md text-primary-fg tabular-nums"
                    aria-hidden
                  >
                    {i + 1}
                  </span>
                  <span>
                    <strong>{step.title}:</strong> {step.text}
                  </span>
                </li>
              ))}
            </ol>
            <p className="mt-5 rounded-xl bg-surface-muted p-3 text-body-sm text-muted">
              Estimates are associations in research data, not diagnoses.{" "}
              <Link to="/about" className="font-semibold text-primary underline">
                Read the limitations
              </Link>
              .
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle as="h2">Live API and model status</CardTitle>
            <CardDescription>From the API's /ready and /models endpoints.</CardDescription>
          </CardHeader>
          <CardContent>
            <ApiStatus />
          </CardContent>
        </Card>
      </section>
    </div>
  );
}
