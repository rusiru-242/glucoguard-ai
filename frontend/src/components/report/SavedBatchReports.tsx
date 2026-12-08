import {
  Bookmark,
  BookmarkCheck,
  Download,
  Eye,
  EyeOff,
  Lock,
  Play,
  Printer,
  Trash2,
} from "lucide-react";
import { useMemo, useState } from "react";
import { Link, useNavigate } from "react-router";
import type { BatchModule } from "@/api/hooks";
import { DEMO_TEXT } from "@/components/ResearchBanner";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader } from "@/components/ui/card";
import { Input, Label, Select } from "@/components/ui/input";
import { Table, Td, Th } from "@/components/ui/table";
import { useAuth } from "@/state/auth";
import { useSavedReports, type SavedBatchReport } from "@/state/savedReports";

const CATEGORY_OPTIONS: { value: BatchModule | "all"; label: string }[] = [
  { value: "all", label: "All categories" },
  { value: "combined", label: "Combined A+B+C" },
  { value: "early-detection", label: "Module A · Early detection" },
  { value: "complications", label: "Module B · Complications" },
  { value: "readmission", label: "Module C · Readmission" },
];

function localDateKey(iso: string): string {
  const d = new Date(iso);
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

function downloadSavedCsv(r: SavedBatchReport) {
  const safeBase = r.datasetName.replace(/\.[^.]+$/, "").replace(/[^a-zA-Z0-9_-]+/g, "_");
  const blob = new Blob([r.csvText], { type: "text/csv;charset=utf-8" });
  const href = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = href;
  a.download = `glucoguard_${r.module}_${safeBase || "batch"}_report.csv`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(href);
}

export function SavedBatchReports({
  onPrintSaved,
}: {
  onPrintSaved?: (r: SavedBatchReport) => void;
}) {
  const { user } = useAuth();
  const { reports, toggleSaveReport, removeReport, setResumeTarget } = useSavedReports();
  const navigate = useNavigate();

  const [savedFilter, setSavedFilter] = useState<"all" | "saved">("all");
  const [category, setCategory] = useState<BatchModule | "all">("all");
  const [dateFilter, setDateFilter] = useState("");
  const [search, setSearch] = useState("");
  const [sortBy, setSortBy] = useState<"newest" | "oldest" | "rows">("newest");
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [printingReport, setPrintingReport] = useState<SavedBatchReport | null>(null);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    const list = reports.filter((r) => {
      if (savedFilter === "saved" && !r.saved) return false;
      if (category !== "all" && r.module !== category) return false;
      if (dateFilter && localDateKey(r.savedAt) !== dateFilter) return false;
      if (q) {
        const hay = [r.datasetName, r.categoryLabel, r.metricLabel, r.savedBy, ...r.filterSummary]
          .join(" ")
          .toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
    return [...list].sort((a, b) => {
      if (sortBy === "oldest") return a.savedAt.localeCompare(b.savedAt);
      if (sortBy === "rows") return b.stats.filteredRows - a.stats.filteredRows;
      return b.savedAt.localeCompare(a.savedAt);
    });
  }, [reports, savedFilter, category, dateFilter, search, sortBy]);

  const handlePrint = (r: SavedBatchReport) => {
    if (onPrintSaved) {
      onPrintSaved(r);
      return;
    }
    setPrintingReport(r);
    window.setTimeout(() => window.print(), 0);
  };

  return (
    <section
      aria-labelledby="saved-batch-reports-h"
      className="space-y-4"
      data-testid="saved-batch-reports"
    >
      <div className="no-print space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 id="saved-batch-reports-h" className="text-headline-sm text-fg">
              Batch analysis history &amp; saved reports
            </h2>
            <p className="text-body-sm text-muted">
              Every batch analysis is recorded automatically — filter by saved status, category,
              date, or dataset name, continue in Batch, export CSV/PDF, or delete.
            </p>
          </div>
          {user ? (
            <Link to="/batch" className={buttonVariants({ variant: "outline", size: "sm" })}>
              Go to Batch analysis
            </Link>
          ) : null}
        </div>

        {!user ? (
          <Alert tone="info" title="Sign in required for saved batch reports">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <span>
                Only authorised users can view, filter, and download batch analysis history.
              </span>
              <Link
                to="/login?next=/report"
                className={buttonVariants({ size: "sm" })}
                data-testid="saved-reports-login-link"
              >
                <Lock className="size-4" aria-hidden /> Sign in
              </Link>
            </div>
          </Alert>
        ) : reports.length === 0 ? (
          <Alert tone="info" title="No batch analyses yet">
            Run a batch file on{" "}
            <Link to="/batch" className="text-primary underline">
              Batch analysis
            </Link>{" "}
            — it will appear here automatically so you can filter, continue, export CSV/PDF, or
            delete it.
          </Alert>
        ) : (
          <>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5" role="search">
              <div className="space-y-1">
                <Label htmlFor="sr-saved">Saved filter</Label>
                <Select
                  id="sr-saved"
                  value={savedFilter}
                  onChange={(e) => setSavedFilter(e.target.value as "all" | "saved")}
                >
                  <option value="all">All analyses</option>
                  <option value="saved">Saved only</option>
                </Select>
              </div>
              <div className="space-y-1">
                <Label htmlFor="sr-category">Category</Label>
                <Select
                  id="sr-category"
                  value={category}
                  onChange={(e) => setCategory(e.target.value as BatchModule | "all")}
                >
                  {CATEGORY_OPTIONS.map((o) => (
                    <option key={o.value} value={o.value}>
                      {o.label}
                    </option>
                  ))}
                </Select>
              </div>
              <div className="space-y-1">
                <Label htmlFor="sr-date">Date</Label>
                <Input
                  id="sr-date"
                  type="date"
                  value={dateFilter}
                  onChange={(e) => setDateFilter(e.target.value)}
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="sr-sort">Sort by</Label>
                <Select
                  id="sr-sort"
                  value={sortBy}
                  onChange={(e) => setSortBy(e.target.value as "newest" | "oldest" | "rows")}
                >
                  <option value="newest">Newest first</option>
                  <option value="oldest">Oldest first</option>
                  <option value="rows">Most rows</option>
                </Select>
              </div>
              <div className="space-y-1">
                <Label htmlFor="sr-search">Search name / dataset</Label>
                <Input
                  id="sr-search"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="e.g. patients.csv or Kidney"
                />
              </div>
            </div>

            <p className="text-body-sm text-muted" data-testid="saved-reports-count">
              {filtered.length} of {reports.length} saved report(s)
            </p>

            {filtered.length === 0 ? (
              <p className="text-body-md text-muted">
                No batch analyses match the selected filter.
              </p>
            ) : (
              <div className="space-y-4">
                {filtered.map((r) => {
                  const isOpen = expandedId === r.id;
                  return (
                    <Card key={r.id} data-testid={`saved-report-${r.id}`}>
                      <CardHeader className="space-y-2">
                        <div className="flex flex-wrap items-start justify-between gap-3">
                          <div className="space-y-1">
                            <div className="flex flex-wrap items-center gap-2">
                              <Badge className="bg-primary-container text-on-primary-container">
                                {r.categoryLabel}
                              </Badge>
                              {r.saved ? <Badge>Saved</Badge> : null}
                              <span className="font-mono text-body-sm font-semibold">
                                {r.datasetName}
                              </span>
                            </div>
                            <CardDescription>
                              {new Date(r.savedAt).toLocaleString()} · by {r.savedBy} · Metric:{" "}
                              {r.metricLabel}
                            </CardDescription>
                          </div>
                          <div className="flex flex-wrap gap-2">
                            <Button
                              type="button"
                              size="sm"
                              variant={r.saved ? "default" : "outline"}
                              onClick={() => toggleSaveReport(r.id)}
                            >
                              {r.saved ? (
                                <>
                                  <BookmarkCheck className="size-4" aria-hidden /> Saved
                                </>
                              ) : (
                                <>
                                  <Bookmark className="size-4" aria-hidden /> Save
                                </>
                              )}
                            </Button>
                            {r.jobId ? (
                              <Button
                                type="button"
                                size="sm"
                                variant="outline"
                                onClick={() => {
                                  setResumeTarget({
                                    jobId: r.jobId!,
                                    module: r.module,
                                    datasetName: r.datasetName,
                                  });
                                  navigate("/batch");
                                }}
                                data-testid={`continue-batch-${r.id}`}
                              >
                                <Play className="size-4" aria-hidden /> Continue in Batch
                              </Button>
                            ) : null}
                            <Button
                              type="button"
                              size="sm"
                              variant="outline"
                              onClick={() => setExpandedId(isOpen ? null : r.id)}
                            >
                              {isOpen ? (
                                <>
                                  <EyeOff className="size-4" aria-hidden /> Hide table
                                </>
                              ) : (
                                <>
                                  <Eye className="size-4" aria-hidden /> View table
                                </>
                              )}
                            </Button>
                            <Button
                              type="button"
                              size="sm"
                              variant="outline"
                              onClick={() => downloadSavedCsv(r)}
                            >
                              <Download className="size-4" aria-hidden /> CSV
                            </Button>
                            <Button type="button" size="sm" onClick={() => handlePrint(r)}>
                              <Printer className="size-4" aria-hidden /> Print / PDF
                            </Button>
                            <Button
                              type="button"
                              size="sm"
                              variant="ghost"
                              aria-label={`Delete saved report ${r.datasetName}`}
                              onClick={() => removeReport(r.id)}
                              data-testid={`delete-batch-${r.id}`}
                            >
                              <Trash2 className="size-4" aria-hidden />
                            </Button>
                          </div>
                        </div>
                      </CardHeader>
                      <CardContent className="space-y-3">
                        <dl className="grid grid-cols-2 gap-2 rounded-xl border border-border bg-surface-muted/40 p-3 text-xs sm:grid-cols-4">
                          <div>
                            <dt className="text-muted">Total rows</dt>
                            <dd className="font-semibold tabular-nums">
                              {r.stats.totalRows.toLocaleString("en-US")} (showing{" "}
                              {r.stats.filteredRows.toLocaleString("en-US")})
                            </dd>
                          </div>
                          <div>
                            <dt className="text-muted">Valid (scored)</dt>
                            <dd className="font-semibold tabular-nums">
                              {r.stats.validRows.toLocaleString("en-US")} ({r.stats.validPct})
                            </dd>
                          </div>
                          <div>
                            <dt className="text-muted">Invalid input</dt>
                            <dd className="font-semibold tabular-nums">
                              {r.stats.invalidRows.toLocaleString("en-US")} ({r.stats.invalidPct})
                            </dd>
                          </div>
                          <div>
                            <dt className="text-muted">Not applicable / Other</dt>
                            <dd className="font-semibold tabular-nums">
                              {r.stats.otherRows.toLocaleString("en-US")} ({r.stats.otherPct})
                            </dd>
                          </div>
                        </dl>

                        {r.filterSummary.length ? (
                          <div className="flex flex-wrap gap-1.5 text-xs">
                            {r.filterSummary.map((tag) => (
                              <span
                                key={tag}
                                className="rounded-md border border-border bg-surface px-2 py-0.5 text-muted"
                              >
                                {tag}
                              </span>
                            ))}
                          </div>
                        ) : null}

                        {isOpen ? (
                          <div className="pt-2">
                            <Table>
                              <thead>
                                <tr>
                                  {r.tableHeaders.map((h) => (
                                    <Th key={h}>{h}</Th>
                                  ))}
                                </tr>
                              </thead>
                              <tbody>
                                {r.tableRows.map((cells, idx) => (
                                  <tr key={`${r.id}-row-${idx}`}>
                                    {cells.map((cell, ci) => (
                                      <Td key={ci} className="text-xs tabular-nums">
                                        {cell}
                                      </Td>
                                    ))}
                                  </tr>
                                ))}
                              </tbody>
                            </Table>
                          </div>
                        ) : null}
                      </CardContent>
                    </Card>
                  );
                })}
              </div>
            )}
          </>
        )}
      </div>

      {printingReport ? (
        <div className="hidden space-y-4 print-only" data-testid="printable-saved-report">
          <header className="space-y-2 border-b border-border pb-3">
            <h2 className="text-title-lg">
              GlucoGuard AI · Saved Batch Report ({printingReport.categoryLabel})
            </h2>
            <p className="text-xs text-muted">
              Research prototype — not a clinical diagnosis tool. {DEMO_TEXT}
            </p>
            <dl className="grid grid-cols-2 gap-2 rounded-lg border border-border bg-surface-muted/40 p-3 text-xs sm:grid-cols-4">
              <div>
                <dt className="text-muted">Dataset</dt>
                <dd className="font-mono font-semibold break-all">{printingReport.datasetName}</dd>
              </div>
              <div>
                <dt className="text-muted">Total rows</dt>
                <dd className="font-semibold tabular-nums">
                  {printingReport.stats.totalRows.toLocaleString("en-US")} (showing{" "}
                  {printingReport.stats.filteredRows.toLocaleString("en-US")})
                </dd>
              </div>
              <div>
                <dt className="text-muted">Valid (scored)</dt>
                <dd className="font-semibold tabular-nums">
                  {printingReport.stats.validRows.toLocaleString("en-US")} (
                  {printingReport.stats.validPct})
                </dd>
              </div>
              <div>
                <dt className="text-muted">Invalid / Other</dt>
                <dd className="font-semibold tabular-nums">
                  {printingReport.stats.invalidRows.toLocaleString("en-US")} (
                  {printingReport.stats.invalidPct}) ·{" "}
                  {printingReport.stats.otherRows.toLocaleString("en-US")} (
                  {printingReport.stats.otherPct})
                </dd>
              </div>
            </dl>
            {printingReport.filterSummary.length ? (
              <p className="text-xs text-muted">
                Active filters: {printingReport.filterSummary.join(" · ")}
              </p>
            ) : null}
          </header>
          <table className="w-full border-collapse text-left text-xs">
            <thead>
              <tr className="border-b-2 border-border bg-surface-muted">
                {printingReport.tableHeaders.map((h) => (
                  <th key={h} className="border border-border px-2 py-1.5 font-semibold">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {printingReport.tableRows.map((cells, idx) => (
                <tr key={`ps-${idx}`} className="border-b border-border">
                  {cells.map((cell, ci) => (
                    <td key={ci} className="border border-border px-2 py-1.5 tabular-nums">
                      {cell}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </section>
  );
}
