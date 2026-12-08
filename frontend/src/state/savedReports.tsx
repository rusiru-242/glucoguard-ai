/**
 * In-memory store for Batch analysis history and saved reports so users can inspect,
 * filter (saved, name, date, category), continue/re-open in Batch, re-export CSV,
 * re-print PDF, and delete without writing patient data to web storage.
 */
import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import type { BatchModule } from "@/api/hooks";
import {
  deleteAccountReport,
  listAccountReports,
  patchAccountReport,
  upsertAccountReport,
} from "@/api/reports";
import { useAuth } from "./auth";

export interface BatchDatasetStats {
  totalRows: number;
  validRows: number;
  invalidRows: number;
  otherRows: number;
  validPct: string;
  invalidPct: string;
  otherPct: string;
  filteredRows: number;
}

export interface SavedBatchReport {
  id: string;
  jobId?: string;
  saved: boolean;
  savedAt: string;
  savedBy: string;
  datasetName: string;
  module: BatchModule;
  categoryLabel: string;
  metricLabel: string;
  filterSummary: string[];
  stats: BatchDatasetStats;
  csvText: string;
  tableHeaders: string[];
  tableRows: string[][];
}

export interface BatchResumeTarget {
  jobId: string;
  module: BatchModule;
  datasetName: string;
}

interface SavedReportsState {
  reports: SavedBatchReport[];
  activeBatch: BatchResumeTarget | null;
  setActiveBatch: (target: BatchResumeTarget | null) => void;
  resumeTarget: BatchResumeTarget | null;
  setResumeTarget: (target: BatchResumeTarget | null) => void;
  recordHistory: (report: Omit<SavedBatchReport, "id" | "savedAt" | "saved">) => void;
  saveReport: (report: Omit<SavedBatchReport, "id" | "savedAt" | "saved">) => SavedBatchReport;
  toggleSaveReport: (id: string) => void;
  removeReport: (id: string) => void;
  clearReports: () => void;
}

const SavedReportsContext = createContext<SavedReportsState | null>(null);

// eslint-disable-next-line react-refresh/only-export-components
export function computeBatchStats(
  rows: { [k: string]: string | undefined }[],
  statusCols: string[],
  filteredRows: number,
): BatchDatasetStats {
  const totalRows = rows.length;
  let validRows = 0;
  let invalidRows = 0;
  let otherRows = 0;

  for (const r of rows) {
    const statuses = statusCols.map((c) => r[c] || "");
    if (statuses.some((s) => s === "ok")) validRows += 1;
    else if (statuses.some((s) => s === "invalid")) invalidRows += 1;
    else otherRows += 1;
  }

  const formatPct = (n: number) => (totalRows ? `${((n / totalRows) * 100).toFixed(1)}%` : "0.0%");
  return {
    totalRows,
    validRows,
    invalidRows,
    otherRows,
    validPct: formatPct(validRows),
    invalidPct: formatPct(invalidRows),
    otherPct: formatPct(otherRows),
    filteredRows,
  };
}

export function SavedReportsProvider({
  children,
  initial = [],
}: {
  children: ReactNode;
  initial?: SavedBatchReport[];
}) {
  const { user, token } = useAuth();
  const [reports, setReports] = useState<SavedBatchReport[]>(initial);
  const [activeBatch, setActiveBatch] = useState<BatchResumeTarget | null>(null);
  const [resumeTarget, setResumeTarget] = useState<BatchResumeTarget | null>(null);

  // Sync batch reports with the signed-in account in the backend DB
  useEffect(() => {
    if (!user || !token) return;
    let cancelled = false;
    void listAccountReports("batch")
      .then((res) => {
        if (cancelled) return;
        const loaded: SavedBatchReport[] = res.items
          .map((item): SavedBatchReport | null => {
            const p = item.payload as Partial<SavedBatchReport>;
            if (!p.datasetName || !p.module || !p.stats) return null;
            return {
              id: item.id,
              ...(p.jobId ? { jobId: p.jobId } : {}),
              saved: item.saved,
              savedAt: p.savedAt || item.updated_at,
              savedBy: p.savedBy || item.username,
              datasetName: p.datasetName,
              module: p.module,
              categoryLabel: p.categoryLabel || p.module,
              metricLabel: p.metricLabel || "Probability",
              filterSummary: Array.isArray(p.filterSummary) ? p.filterSummary : [],
              stats: p.stats,
              csvText: p.csvText || "",
              tableHeaders: Array.isArray(p.tableHeaders) ? p.tableHeaders : [],
              tableRows: Array.isArray(p.tableRows) ? p.tableRows : [],
            };
          })
          .filter((x): x is SavedBatchReport => x !== null);
        setReports((prev) => {
          const byId = new Map<string, SavedBatchReport>();
          for (const r of loaded) byId.set(r.id, r);
          for (const r of prev) if (!byId.has(r.id)) byId.set(r.id, r);
          return [...byId.values()].sort((a, b) => b.savedAt.localeCompare(a.savedAt));
        });
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [user, token]);

  const value = useMemo<SavedReportsState>(
    () => ({
      reports,
      activeBatch,
      setActiveBatch,
      resumeTarget,
      setResumeTarget,
      recordHistory(input) {
        if (!input.jobId) return;
        setReports((prev) => {
          if (prev.some((r) => r.jobId === input.jobId)) return prev;
          const created: SavedBatchReport = {
            ...input,
            id: `batch-${input.jobId}`,
            saved: false,
            savedAt: new Date().toISOString(),
          };
          if (token) {
            void upsertAccountReport(created.id, {
              kind: "batch",
              saved: false,
              payload: created as unknown as Record<string, unknown>,
            }).catch(() => {});
          }
          return [created, ...prev];
        });
      },
      saveReport(input) {
        const now = new Date().toISOString();
        const id = input.jobId
          ? `batch-${input.jobId}`
          : `rep-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`;
        const created: SavedBatchReport = {
          ...input,
          id,
          saved: true,
          savedAt: now,
        };
        if (token) {
          void upsertAccountReport(id, {
            kind: "batch",
            saved: true,
            payload: created as unknown as Record<string, unknown>,
          }).catch(() => {});
        }
        setReports((prev) => {
          const existingIdx = prev.findIndex(
            (r) => (input.jobId && r.jobId === input.jobId) || r.id === id,
          );
          if (existingIdx >= 0) {
            const next = [...prev];
            next[existingIdx] = created;
            return next;
          }
          return [created, ...prev];
        });
        return created;
      },
      toggleSaveReport(id) {
        setReports((prev) =>
          prev.map((r) => {
            if (r.id !== id) return r;
            const nextSaved = !r.saved;
            if (token) {
              void patchAccountReport(id, { saved: nextSaved }).catch(() => {});
            }
            return { ...r, saved: nextSaved };
          }),
        );
      },
      removeReport(id) {
        setReports((prev) => prev.filter((r) => r.id !== id));
        if (token) {
          void deleteAccountReport(id);
        }
      },
      clearReports() {
        setReports([]);
      },
    }),
    [reports, activeBatch, resumeTarget, token],
  );

  return <SavedReportsContext.Provider value={value}>{children}</SavedReportsContext.Provider>;
}

// eslint-disable-next-line react-refresh/only-export-components
export function useSavedReports(): SavedReportsState {
  const ctx = useContext(SavedReportsContext);
  if (!ctx) throw new Error("useSavedReports must be used inside SavedReportsProvider");
  return ctx;
}
