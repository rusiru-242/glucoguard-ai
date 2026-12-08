/**
 * Minimal typed client for the GlucoGuard AI API. The frontend only calls the API: no model
 * logic runs in the browser. No API key is ever sent from here (see README: put the API behind
 * a gateway instead of embedding a key in a public bundle).
 */
import type { components } from "./schema";
import { watchSlow, wakeStore } from "./wake";

export type Problem = components["schemas"]["Problem"];

export const API_BASE_URL: string = (
  import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:8000/api/v1"
).replace(/\/+$/, "");

/** In-memory Bearer JWT (never persisted to localStorage, sessionStorage, or cookies). */
let accessToken: string | null = null;

export function setAccessToken(token: string | null): void {
  accessToken = token;
}

export function getAccessToken(): string | null {
  return accessToken;
}

export const WAKING_MESSAGE =
  "Waking up the server — this can take up to a minute on the free plan. Please try again in " +
  "a moment.";

export class ApiError extends Error {
  readonly status: number;
  readonly problem: Problem | null;
  constructor(status: number, problem: Problem | null, fallback: string) {
    super(problem?.detail || problem?.title || fallback);
    this.name = "ApiError";
    this.status = status;
    this.problem = problem;
  }
}

async function parseProblem(res: Response): Promise<Problem | null> {
  const type = res.headers.get("content-type") ?? "";
  if (!type.includes("json")) return null;
  try {
    return (await res.json()) as Problem;
  } catch {
    return null;
  }
}

export function apiUrl(path: string, params?: Record<string, string | number | boolean>): string {
  const url = `${API_BASE_URL}${path}`;
  if (!params) return url;
  const qs = new URLSearchParams(Object.entries(params).map(([k, v]) => [k, String(v)]));
  return `${url}?${qs.toString()}`;
}

export async function request<T>(
  path: string,
  init: RequestInit & { params?: Record<string, string | number | boolean> } = {},
): Promise<T> {
  const { params, ...rest } = init;
  let res: Response;
  try {
    // a sleeping free-plan API answers late: after a few seconds the app shows "waking up"
    res = await watchSlow(
      fetch(apiUrl(path, params), {
        ...rest,
        // never cache prediction traffic in the HTTP cache
        cache: "no-store",
        headers: {
          Accept: "application/json",
          ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
          ...(rest.headers ?? {}),
        },
      }),
    );
  } catch {
    wakeStore.suspect();
    throw new ApiError(0, null, WAKING_MESSAGE);
  }
  if (!res.ok) {
    const problem = await parseProblem(res);
    // the host's own gateway error while the API starts (not an API problem response)
    if (!problem && [502, 503, 504].includes(res.status)) {
      wakeStore.suspect();
      throw new ApiError(res.status, null, WAKING_MESSAGE);
    }
    throw new ApiError(res.status, problem, `Request failed (HTTP ${res.status})`);
  }
  return (await res.json()) as T;
}

export function postJson<T>(
  path: string,
  body: unknown,
  params?: Record<string, string | number | boolean>,
): Promise<T> {
  return request<T>(path, {
    method: "POST",
    body: JSON.stringify(body),
    headers: { "Content-Type": "application/json" },
    ...(params ? { params } : {}),
  });
}
