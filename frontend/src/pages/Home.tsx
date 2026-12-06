import { ArrowRight, CheckCircle2, CircleAlert, Loader2 } from "lucide-react";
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
      <p className="flex items-center gap-2 text-sm font-medium" role="status">
        {ok ? (
          <CheckCircle2 className="size-5 text-ok" aria-hidden />
        ) : (
          <CircleAlert className="size-5 text-critical" aria-hidden />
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
          <table className="w-full text-sm">
            <caption className="sr-only">Models served by the API</caption>
            <thead>
              <tr className="text-left text-muted">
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
                  <tr key={m.id} className="border-t border-border">
                    <td className="py-1.5 pr-4 font-mono text-xs">{m.id}</td>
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

export function HomePage() {
  return (
    <div className="space-y-10">
      <section className="space-y-4">
        <p className="text-sm font-semibold uppercase tracking-wide text-primary">
          Detect → Protect → Predict
        </p>
        <h1 className="text-3xl font-bold md:text-4xl">GlucoGuard AI</h1>
        <p className="max-w-3xl text-lg text-muted">
          A research prototype that brings three diabetes prediction models together: early
          detection for people without a diagnosis, complication risk for people with diabetes, and
          30-day readmission after a hospital stay. It shows estimates with their uncertainty and
          the factors each model associated with them.
        </p>
        <div className="flex flex-wrap gap-3">
          <Button asChild>
            <Link to="/assess">
              Start an individual assessment <ArrowRight aria-hidden />
            </Link>
          </Button>
          <Button asChild variant="outline">
            <Link to="/batch">Analyse a file (batch)</Link>
          </Button>
          <Button asChild variant="outline">
            <Link to="/about">Methods &amp; limitations</Link>
          </Button>
        </div>
      </section>

      <section aria-labelledby="modules-h" className="space-y-4">
        <h2 id="modules-h" className="text-xl font-semibold">
          The three modules
        </h2>
        <div className="grid gap-4 md:grid-cols-3">
          {MODULE_INFO.map((m) => (
            <Card key={m.code}>
              <CardHeader>
                <p className="text-xs font-semibold uppercase tracking-wide text-primary">
                  Module {m.code} · {m.step}
                </p>
                <CardTitle>{m.title}</CardTitle>
                <CardDescription>{m.who}</CardDescription>
              </CardHeader>
              <CardContent className="space-y-2 text-sm">
                <p>{m.what}</p>
                <p className="text-muted">{m.data}</p>
              </CardContent>
            </Card>
          ))}
        </div>
      </section>

      <section aria-labelledby="how-h" className="grid gap-6 md:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle as="h2" id="how-h">
              How to use it
            </CardTitle>
          </CardHeader>
          <CardContent>
            <ol className="list-decimal space-y-2 pl-5 text-sm">
              <li>
                <strong>Individual:</strong> enter what you know in the assessment form. The preview
                shows which modules will run and which missing values would stop them.
              </li>
              <li>
                <strong>Report:</strong> each module gets its own card with a status, the estimate,
                how the threshold was chosen and the factors behind it. Print or save it as a PDF.
              </li>
              <li>
                <strong>Batch:</strong> download a template, fill one row per person, upload it, and
                download the results when the job is done.
              </li>
              <li>
                <strong>Model performance:</strong> held-out test results, calibration and subgroup
                checks for every model.
              </li>
            </ol>
            <p className="mt-4 text-sm text-muted">
              Estimates are associations in research data, not diagnoses.{" "}
              <Link to="/about" className="text-primary underline">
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
