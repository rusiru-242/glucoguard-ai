import { useMutation, useQuery } from "@tanstack/react-query";
import { ApiError, apiUrl, postJson, request } from "./client";
import type {
  CombinedInput,
  CombinedResult,
  ComplicationsResponse,
  Evaluation,
  GlobalExplanation,
  Job,
  JobAccepted,
  JobSummary,
  Limits,
  ModelList,
  Ready,
} from "./types";

export const BATCH_MODULES = [
  "combined",
  "early-detection",
  "complications",
  "readmission",
] as const;
export type BatchModule = (typeof BATCH_MODULES)[number];
export type ExplainMode = "none" | "high_risk" | "all";

/** /ready answers 503 with a JSON body when models are missing: surface that body. */
async function fetchReady(): Promise<Ready> {
  try {
    return await request<Ready>("/ready");
  } catch (e) {
    if (e instanceof ApiError && e.status === 503 && e.problem) {
      return e.problem as unknown as Ready;
    }
    throw e;
  }
}

/** The deployment's batch limits (rows, explanation modes); static per deployment. */
export function useLimits() {
  return useQuery({
    queryKey: ["limits"],
    queryFn: () => request<Limits>("/limits"),
    staleTime: Infinity,
  });
}

export function useReady() {
  return useQuery({ queryKey: ["ready"], queryFn: fetchReady, refetchInterval: 30_000 });
}

export function useModels() {
  return useQuery({
    queryKey: ["models"],
    queryFn: () => request<ModelList>("/models"),
    staleTime: Infinity,
  });
}

export function useEvaluation(modelId: string | null | undefined) {
  return useQuery({
    queryKey: ["evaluation", modelId],
    queryFn: () => request<Evaluation>(`/models/${modelId}/evaluation`),
    enabled: Boolean(modelId),
    staleTime: Infinity,
  });
}

export function useGlobalExplanation(modelId: string | null | undefined) {
  return useQuery({
    queryKey: ["global", modelId],
    queryFn: () => request<GlobalExplanation>(`/models/${modelId}/explanations/global`),
    enabled: Boolean(modelId),
    staleTime: Infinity,
  });
}

/**
 * Individual assessments are sent with `strict=true`: the API answers 422
 * (required-fields-missing) if a model of a module that would run lacks an input. The form
 * already blocks submitting until every required field is filled, so this is a second check.
 */
export function usePredictCombined() {
  return useMutation({
    mutationFn: (body: CombinedInput) =>
      postJson<CombinedResult>("/predict/combined", body, { explain: true, strict: true }),
  });
}

/** Research view only: Module B with the exploratory and research models. */
export function useResearchComplications(body: Record<string, unknown> | null, enabled: boolean) {
  return useQuery({
    // the body is the in-memory form record; the query cache is memory-only
    queryKey: ["research-complications", body],
    queryFn: () =>
      postJson<ComplicationsResponse>("/predict/complications", body, {
        explain: true,
        include_exploratory: true,
        include_research_models: true,
        // the research models' inputs (BUN, uric acid, history of CVD) are required too
        strict: true,
      }),
    enabled: enabled && body !== null,
    staleTime: Infinity,
    gcTime: 5 * 60_000,
  });
}

export async function uploadBatch(
  module: BatchModule,
  file: File,
  explain: ExplainMode,
): Promise<JobAccepted> {
  const form = new FormData();
  form.append("file", file);
  return request<JobAccepted>(`/batch/${module}`, {
    method: "POST",
    body: form,
    params: { explain },
  });
}

export function useJob(jobId: string | null) {
  return useQuery({
    queryKey: ["job", jobId],
    queryFn: () => request<Job>(`/batch/jobs/${jobId}`),
    enabled: Boolean(jobId),
    refetchInterval: (q) => {
      const s = q.state.data?.status;
      return s === "done" || s === "failed" ? false : 750;
    },
  });
}

export function useJobSummary(jobId: string | null, done: boolean) {
  return useQuery({
    queryKey: ["job-summary", jobId],
    queryFn: () => request<JobSummary>(`/batch/jobs/${jobId}/summary`),
    enabled: Boolean(jobId) && done,
    staleTime: Infinity,
  });
}

/** Results are fetched as CSV text into memory for the table (never stored). */
export function useJobResults(jobId: string | null, done: boolean) {
  return useQuery({
    queryKey: ["job-results", jobId],
    queryFn: async () => {
      const res = await fetch(apiUrl(`/batch/jobs/${jobId}/results`, { format: "csv" }), {
        cache: "no-store",
      });
      if (!res.ok) {
        let problem = null;
        try {
          problem = await res.json();
        } catch {
          /* not JSON */
        }
        throw new ApiError(res.status, problem, `Results unavailable (HTTP ${res.status})`);
      }
      return res.text();
    },
    enabled: Boolean(jobId) && done,
    staleTime: Infinity,
    gcTime: 10 * 60_000,
  });
}

export function resultsUrl(jobId: string, format: "csv" | "xlsx"): string {
  return apiUrl(`/batch/jobs/${jobId}/results`, { format });
}

export function templateUrl(module: BatchModule, format: "csv" | "xlsx"): string {
  return apiUrl(`/templates/${module}.${format}`);
}
