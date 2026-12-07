/**
 * Patient data lives only in this React state (memory). It is never written to localStorage,
 * sessionStorage, IndexedDB, cookies or the URL; a page reload clears it. See
 * frontend/README.md ("Privacy").
 */
import { createContext, useContext, useMemo, useState, type ReactNode } from "react";
import type { CombinedInput, CombinedResult } from "@/api/types";
import { emptyValues, type FormValues } from "@/lib/payload";
import { newReportId } from "@/lib/report";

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
  clear: () => void;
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
  const [values, setValues] = useState<FormValues>(emptyValues);
  const [request, setRequest] = useState<CombinedInput | null>(initial?.request ?? null);
  const [result, setResult] = useState<CombinedResult | null>(initial?.result ?? null);
  const [receivedAt, setReceivedAt] = useState<Date | null>(initial ? new Date() : null);
  const [reportId, setReportId] = useState<string | null>(initial ? newReportId : null);
  const [preparedFor, setPreparedFor] = useState("");
  const [researchView, setResearchView] = useState(false);
  const value = useMemo<Assessment>(
    () => ({
      values,
      setValues,
      request,
      result,
      receivedAt,
      reportId,
      preparedFor,
      setPreparedFor,
      setReport: (req, res) => {
        setRequest(req);
        setResult(res);
        setReceivedAt(new Date());
        setReportId(newReportId());
        setPreparedFor("");
      },
      researchView,
      setResearchView,
      clear: () => {
        setValues(emptyValues());
        setRequest(null);
        setResult(null);
        setReceivedAt(null);
        setReportId(null);
        setPreparedFor("");
      },
    }),
    [values, request, result, receivedAt, reportId, preparedFor, researchView],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

// eslint-disable-next-line react-refresh/only-export-components
export function useAssessment(): Assessment {
  const v = useContext(Ctx);
  if (!v) throw new Error("useAssessment outside AssessmentProvider");
  return v;
}
