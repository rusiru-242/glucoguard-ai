import { Bookmark, BookmarkCheck, Eye, Pencil, Trash2 } from "lucide-react";
import { useMemo, useState } from "react";
import { useNavigate } from "react-router";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader } from "@/components/ui/card";
import { Input, Label, Select } from "@/components/ui/input";
import { useAssessment, type PatientModuleCode } from "@/state/assessment";

function localDateKey(iso: string): string {
  const d = new Date(iso);
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

export function PatientHistorySection() {
  const {
    history,
    reportId,
    openHistoryEntry,
    loadForEdit,
    toggleSaveHistory,
    deleteHistoryEntry,
  } = useAssessment();
  const navigate = useNavigate();

  const [savedFilter, setSavedFilter] = useState<"all" | "saved">("all");
  const [moduleFilter, setModuleFilter] = useState<PatientModuleCode | "combined_bc" | "all">(
    "all",
  );
  const [search, setSearch] = useState("");
  const [dateFilter, setDateFilter] = useState("");

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return history.filter((e) => {
      if (savedFilter === "saved" && !e.saved) return false;
      if (moduleFilter === "combined_bc") {
        if (!(e.modulesRun.includes("B") && e.modulesRun.includes("C"))) return false;
      } else if (moduleFilter !== "all" && !e.modulesRun.includes(moduleFilter)) {
        return false;
      }
      if (dateFilter && localDateKey(e.createdAt) !== dateFilter) return false;
      if (q) {
        const hay = [
          e.patientName,
          e.id,
          e.preparedFor,
          ...e.modulesRun.map((m) => `module ${m}`),
          e.result.modules.early_detection.risk_category ?? "",
          e.result.modules.readmission.risk_category ?? "",
        ]
          .join(" ")
          .toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [history, savedFilter, moduleFilter, dateFilter, search]);

  if (history.length === 0) return null;

  return (
    <section
      aria-labelledby="patient-history-h"
      className="no-print space-y-4"
      data-testid="patient-history-section"
    >
      <div>
        <h2 id="patient-history-h" className="text-headline-sm text-fg">
          Patient assessment history
        </h2>
        <p className="text-body-sm text-muted">
          Filter past individual assessments by saved status, patient name/ID, module, or date —
          re-open any report, edit inputs to continue, or delete it.
        </p>
      </div>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4" role="search">
        <div className="space-y-1">
          <Label htmlFor="ph-saved">Saved filter</Label>
          <Select
            id="ph-saved"
            value={savedFilter}
            onChange={(e) => setSavedFilter(e.target.value as "all" | "saved")}
          >
            <option value="all">All assessments</option>
            <option value="saved">Saved only</option>
          </Select>
        </div>
        <div className="space-y-1">
          <Label htmlFor="ph-module">Category</Label>
          <Select
            id="ph-module"
            value={moduleFilter}
            onChange={(e) =>
              setModuleFilter(e.target.value as PatientModuleCode | "combined_bc" | "all")
            }
          >
            <option value="all">All categories</option>
            <option value="A">Module A · Early detection</option>
            <option value="B">Module B · Complications</option>
            <option value="C">Module C · Readmission</option>
            <option value="combined_bc">Combined (B + C)</option>
          </Select>
        </div>
        <div className="space-y-1">
          <Label htmlFor="ph-date">Date</Label>
          <Input
            id="ph-date"
            type="date"
            value={dateFilter}
            onChange={(e) => setDateFilter(e.target.value)}
          />
        </div>
        <div className="space-y-1">
          <Label htmlFor="ph-search">Search name / ID</Label>
          <Input
            id="ph-search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="e.g. demo-P1 or report ID"
          />
        </div>
      </div>

      <p className="text-body-sm text-muted" data-testid="patient-history-count">
        {filtered.length} of {history.length} patient assessment(s)
      </p>

      {filtered.length === 0 ? (
        <Alert tone="info" title="No matching assessments">
          No patient assessments match your current filter.
        </Alert>
      ) : (
        <div className="space-y-3">
          {filtered.map((e) => {
            const isActive = reportId === e.id;
            return (
              <Card
                key={e.id}
                className={isActive ? "border-primary/60" : undefined}
                data-testid={`patient-history-${e.id}`}
              >
                <CardHeader className="pb-3">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-semibold text-fg">{e.patientName}</span>
                        <span className="font-mono text-xs text-muted">{e.id}</span>
                        {e.saved ? (
                          <Badge className="bg-primary-container text-on-primary-container">
                            Saved
                          </Badge>
                        ) : null}
                        {isActive ? <Badge>Viewing</Badge> : null}
                      </div>
                      <CardDescription>
                        {new Date(e.createdAt).toLocaleString()}
                        {e.preparedFor ? ` · Prepared for: ${e.preparedFor}` : ""}
                      </CardDescription>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      <Button
                        type="button"
                        size="sm"
                        variant={e.saved ? "default" : "outline"}
                        onClick={() => toggleSaveHistory(e.id)}
                        data-testid={`save-patient-${e.id}`}
                      >
                        {e.saved ? (
                          <>
                            <BookmarkCheck className="size-4" aria-hidden /> Saved
                          </>
                        ) : (
                          <>
                            <Bookmark className="size-4" aria-hidden /> Save
                          </>
                        )}
                      </Button>
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        onClick={() => {
                          openHistoryEntry(e.id);
                          window.scrollTo?.({ top: 0, behavior: "smooth" });
                        }}
                      >
                        <Eye className="size-4" aria-hidden /> View report
                      </Button>
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        onClick={() => {
                          loadForEdit(e.id);
                          navigate("/assess");
                        }}
                        data-testid={`edit-patient-${e.id}`}
                      >
                        <Pencil className="size-4" aria-hidden /> Edit / Continue
                      </Button>
                      <Button
                        type="button"
                        size="sm"
                        variant="ghost"
                        aria-label={`Delete patient assessment ${e.patientName}`}
                        onClick={() => deleteHistoryEntry(e.id)}
                        data-testid={`delete-patient-${e.id}`}
                      >
                        <Trash2 className="size-4" aria-hidden />
                      </Button>
                    </div>
                  </div>
                </CardHeader>
                <CardContent className="pt-0">
                  <div className="flex flex-wrap gap-1.5 text-xs">
                    {e.modulesRun.length ? (
                      e.modulesRun.map((m) => (
                        <span
                          key={m}
                          className="rounded-md border border-border bg-surface-muted px-2 py-0.5 font-medium"
                        >
                          Module {m}
                        </span>
                      ))
                    ) : (
                      <span className="text-muted">No modules scored</span>
                    )}
                  </div>
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}
    </section>
  );
}
