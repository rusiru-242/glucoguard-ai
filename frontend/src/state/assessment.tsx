/**
 * Patient data lives only in this React state (memory). It is never written to localStorage,
 * sessionStorage, IndexedDB, cookies or the URL; a page reload clears it. See
 * frontend/README.md ("Privacy").
 */
import { createContext, useContext, useMemo, useState, type ReactNode } from "react";
import type { CombinedInput, CombinedResult } from "@/api/types";
import { emptyValues, fromCombinedInput, type FormValues } from "@/lib/payload";
import { newReportId } from "@/lib/report";

export type PatientModuleCode = "A" | "B" | "C";

export interface PatientHistoryEntry {
  id: string;
  patientName: string;
  createdAt: string;
  saved: boolean;
  modulesRun: PatientModuleCode[];
  values: FormValues;
  request: CombinedInput;
  result: CombinedResult;
  researchView: boolean;
  preparedFor: string;
}

export interface Assessment {
  values: FormValues;
  setValues: (v: FormValues) => void;
  request: CombinedInput | null;
  result: CombinedResult | null;
  receivedAt: Date | null;
  /** random reference made in the browser for each report (printed in the header) */
  reportId: string | null;
  /** "Prepared for" label typed on the report: printed only, never sent */
  preparedFor: string;
  setPreparedFor: (v: string) => void;
  setReport: (request: CombinedInput, result: CombinedResult) => void;
  /** Research view: research-only inputs on the form, research models on the report */
  researchView: boolean;
  setResearchView: (on: boolean) => void;
  /** Every individual assessment run in this session (in memory only) */
  history: PatientHistoryEntry[];
  openHistoryEntry: (id: string) => void;
  closeActiveReport: () => void;
  loadForEdit: (id: string) => void;
  toggleSaveHistory: (id: string) => void;
  deleteHistoryEntry: (id: string) => void;
  clear: () => void;
}

function modulesRunOf(res: CombinedResult): PatientModuleCode[] {
  const out: PatientModuleCode[] = [];
  if (res.modules.early_detection.status === "ok") out.push("A");
  if (res.modules.complications.status === "ok") out.push("B");
  if (res.modules.readmission.status === "ok") out.push("C");
  return out;
}

const Ctx = createContext<Assessment | null>(null);

export function AssessmentProvider({
  children,
  initial,
}: {
  children: ReactNode;
  /** Starting state (tests); still memory only. */
  initial?: { request: CombinedInput; result: CombinedResult };
}) {
  const initialId = useMemo(() => (initial ? newReportId() : null), [initial]);
  const initialDate = useMemo(() => (initial ? new Date() : null), [initial]);

  const [values, setValues] = useState<FormValues>(() =>
    initial ? { ...emptyValues(), ...fromCombinedInput(initial.request) } : emptyValues(),
  );
  const [request, setRequest] = useState<CombinedInput | null>(initial?.request ?? null);
  const [result, setResult] = useState<CombinedResult | null>(initial?.result ?? null);
  const [receivedAt, setReceivedAt] = useState<Date | null>(initialDate);
  const [reportId, setReportId] = useState<string | null>(initialId);
  const [preparedFor, setPreparedFor] = useState("");
  const [researchView, setResearchView] = useState(false);
  const [history, setHistory] = useState<PatientHistoryEntry[]>(() =>
    initial && initialId && initialDate
      ? [
          {
            id: initialId,
            patientName: initial.result.patient_id?.trim() || "Unnamed patient",
            createdAt: initialDate.toISOString(),
            saved: false,
            modulesRun: modulesRunOf(initial.result),
            values: { ...emptyValues(), ...fromCombinedInput(initial.request) },
            request: initial.request,
            result: initial.result,
            researchView: false,
            preparedFor: "",
          },
        ]
      : [],
  );

  const value = useMemo<Assessment>(
    () => ({
      values,
      setValues,
      request,
      result,
      receivedAt,
      reportId,
      preparedFor,
      setPreparedFor: (v) => {
        setPreparedFor(v);
        if (reportId) {
          setHistory((prev) => prev.map((e) => (e.id === reportId ? { ...e, preparedFor: v } : e)));
        }
      },
      setReport: (req, res) => {
        const id = newReportId();
        const now = new Date();
        const snapshotValues = { ...emptyValues(), ...fromCombinedInput(req), ...values };
        setRequest(req);
        setResult(res);
        setReceivedAt(now);
        setReportId(id);
        setPreparedFor("");
        const entry: PatientHistoryEntry = {
          id,
          patientName: res.patient_id?.trim() || "Unnamed patient",
          createdAt: now.toISOString(),
          saved: false,
          modulesRun: modulesRunOf(res),
          values: snapshotValues,
          request: req,
          result: res,
          researchView,
          preparedFor: "",
        };
        setHistory((prev) => [entry, ...prev]);
      },
      researchView,
      setResearchView,
      history,
      openHistoryEntry: (id) => {
        const entry = history.find((e) => e.id === id);
        if (!entry) return;
        setValues(entry.values);
        setRequest(entry.request);
        setResult(entry.result);
        setReceivedAt(new Date(entry.createdAt));
        setReportId(entry.id);
        setPreparedFor(entry.preparedFor);
        setResearchView(entry.researchView);
      },
      closeActiveReport: () => {
        setRequest(null);
        setResult(null);
        setReceivedAt(null);
        setReportId(null);
        setPreparedFor("");
      },
      loadForEdit: (id) => {
        const entry = history.find((e) => e.id === id);
        if (!entry) return;
        setValues({ ...emptyValues(), ...entry.values });
        setResearchView(entry.researchView);
      },
      toggleSaveHistory: (id) => {
        setHistory((prev) => prev.map((e) => (e.id === id ? { ...e, saved: !e.saved } : e)));
      },
      deleteHistoryEntry: (id) => {
        setHistory((prev) => prev.filter((e) => e.id !== id));
        if (reportId === id) {
          setRequest(null);
          setResult(null);
          setReceivedAt(null);
          setReportId(null);
          setPreparedFor("");
        }
      },
      clear: () => {
        setValues(emptyValues());
        setRequest(null);
        setResult(null);
        setReceivedAt(null);
        setReportId(null);
        setPreparedFor("");
      },
    }),
    [values, request, result, receivedAt, reportId, preparedFor, researchView, history],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

// eslint-disable-next-line react-refresh/only-export-components
export function useAssessment(): Assessment {
  const v = useContext(Ctx);
  if (!v) throw new Error("useAssessment outside AssessmentProvider");
  return v;
}

// eslint-disable-next-line react-refresh/only-export-components
export function useOptionalAssessment(): Assessment | null {
  return useContext(Ctx);
}
