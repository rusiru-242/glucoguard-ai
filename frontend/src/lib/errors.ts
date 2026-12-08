import { ApiError } from "@/api/client";

/** Plain-language messages for API errors (problem+json), including the batch limits. */
export function describeError(err: unknown): { title: string; detail: string; fields: string[] } {
  if (!(err instanceof ApiError)) {
    return { title: "Something went wrong", detail: String(err), fields: [] };
  }
  const p = err.problem;
  const fields = (p?.field_errors ?? []).map((f) => `${f.loc.join(".")}: ${f.msg}`);
  const detail = p?.detail ?? err.message;
  // no answer, or the host's gateway error while a sleeping free-plan API starts
  if (err.status === 0 || (!p && [502, 503, 504].includes(err.status))) {
    return { title: "The server is starting", detail: err.message, fields };
  }
  switch (err.status) {
    case 413:
      return { title: "File too large", detail, fields };
    case 415:
      return { title: "File type not accepted", detail, fields };
    case 422:
      return { title: p?.title ?? "The request could not be processed", detail, fields };
    case 503:
      return { title: "Models not loaded", detail, fields };
    default:
      return { title: p?.title ?? `Request failed (HTTP ${err.status})`, detail, fields };
  }
}
