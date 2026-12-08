/**
 * Typed client helpers for account-scoped saved reports (/api/v1/reports).
 * Every call uses the Bearer JWT attached automatically by api/client.ts.
 */
import { request } from "./client";

export type ReportKind = "patient" | "batch";

export interface SavedReportRecord {
  id: string;
  username: string;
  kind: ReportKind;
  saved: boolean;
  payload: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export function listAccountReports(kind?: ReportKind): Promise<{ items: SavedReportRecord[] }> {
  return request<{ items: SavedReportRecord[] }>("/reports", kind ? { params: { kind } } : {});
}

export function upsertAccountReport(
  id: string,
  body: { kind: ReportKind; saved: boolean; payload: Record<string, unknown> },
): Promise<SavedReportRecord> {
  return request<SavedReportRecord>(`/reports/${encodeURIComponent(id)}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function patchAccountReport(
  id: string,
  body: { saved?: boolean; payload?: Record<string, unknown> },
): Promise<SavedReportRecord> {
  return request<SavedReportRecord>(`/reports/${encodeURIComponent(id)}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export async function deleteAccountReport(id: string): Promise<void> {
  try {
    await request<unknown>(`/reports/${encodeURIComponent(id)}`, { method: "DELETE" });
  } catch {
    // 204 No Content has no JSON body, or report may already be deleted
  }
}
