"use client";

import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  MagnifyingGlass,
  FileText,
  Wrench,
  ArrowClockwise,
  CircleNotch,
  CheckCircle,
  Warning,
  XCircle,
  ArrowLeft,
  CaretRight,
} from "@phosphor-icons/react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { adminApi } from "@/lib/api";
import type { AuditReportSummary, AuditReportFull, AuditFinding } from "@/types/api";
import { cn } from "@/lib/utils";
import { toast } from "sonner";

// ── Severity helpers ─────────────────────────────────────────────────────────

const SEVERITY_ORDER: Record<string, number> = {
  critical: 0,
  high: 1,
  medium: 2,
  low: 3,
  info: 4,
};

const SEVERITY_COLORS: Record<string, string> = {
  critical: "bg-red-500/20 text-red-400",
  high: "bg-orange-500/20 text-orange-400",
  medium: "bg-yellow-500/20 text-yellow-400",
  low: "bg-blue-500/20 text-blue-400",
  info: "bg-zinc-500/20 text-zinc-400",
};

function SeverityBadge({ severity }: { severity: string }) {
  return (
    <span
      className={cn(
        "inline-block px-2 py-0.5 rounded text-xs font-semibold uppercase",
        SEVERITY_COLORS[severity] ?? "bg-zinc-500/20 text-zinc-400"
      )}
    >
      {severity}
    </span>
  );
}

const STATUS_COLORS: Record<string, string> = {
  running: "text-amber-400",
  completed: "text-emerald-400",
  failed: "text-red-400",
  fix_in_progress: "text-blue-400",
  fix_completed: "text-cyan-400",
};

function StatusIcon({ status }: { status: string }) {
  if (status === "running" || status === "fix_in_progress") {
    return <CircleNotch size={14} weight="bold" className="animate-spin text-amber-400" />;
  }
  if (status === "completed" || status === "fix_completed") {
    return <CheckCircle size={14} weight="fill" className="text-emerald-400" />;
  }
  if (status === "failed") {
    return <XCircle size={14} weight="fill" className="text-red-400" />;
  }
  return <Warning size={14} className="text-zinc-400" />;
}

function formatDate(iso: string | undefined | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  return d.toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

// ── Main Component ───────────────────────────────────────────────────────────

export function AuditDashboard() {
  const [selectedReportId, setSelectedReportId] = useState<string | null>(null);

  return (
    <div className="space-y-4">
      {selectedReportId ? (
        <AuditReportView
          reportId={selectedReportId}
          onBack={() => setSelectedReportId(null)}
        />
      ) : (
        <AuditReportsList onSelect={setSelectedReportId} />
      )}
    </div>
  );
}

// ── Panel A: Reports List ────────────────────────────────────────────────────

function AuditReportsList({ onSelect }: { onSelect: (id: string) => void }) {
  const queryClient = useQueryClient();

  const { data, isLoading, isFetching } = useQuery({
    queryKey: ["admin-audit-reports"],
    queryFn: () => adminApi.sdlcAuditReports(50, 0),
    refetchInterval: 10_000,
  });

  const triggerMut = useMutation({
    mutationFn: adminApi.sdlcTriggerAudit,
    onSuccess: (res) => {
      toast.success(`Audit started: ${res.report_id.slice(0, 8)}...`);
      queryClient.invalidateQueries({ queryKey: ["admin-audit-reports"] });
    },
    onError: () => toast.error("Failed to trigger audit"),
  });

  const reports: AuditReportSummary[] = data?.reports ?? [];

  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <MagnifyingGlass size={20} className="text-amber-500" />
          <h3 className="text-lg font-semibold">Audit Reports</h3>
          {isFetching && <CircleNotch size={14} className="animate-spin text-muted-foreground" />}
        </div>
        <button
          onClick={() => triggerMut.mutate()}
          disabled={triggerMut.isPending}
          className={cn(
            "flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-colors",
            "bg-amber-500/20 text-amber-400 hover:bg-amber-500/30",
            triggerMut.isPending && "opacity-50 cursor-not-allowed"
          )}
        >
          {triggerMut.isPending ? (
            <CircleNotch size={14} weight="bold" className="animate-spin" />
          ) : (
            <ArrowClockwise size={14} weight="bold" />
          )}
          Run New Audit
        </button>
      </div>

      {/* Reports table */}
      {isLoading ? (
        <div className="flex items-center justify-center py-20">
          <CircleNotch size={32} weight="bold" className="animate-spin text-primary" />
        </div>
      ) : reports.length === 0 ? (
        <div className="text-center py-16 text-muted-foreground">
          <MagnifyingGlass size={48} className="mx-auto mb-3 opacity-40" />
          <p className="text-sm">No audit reports yet. Click &quot;Run New Audit&quot; to get started.</p>
        </div>
      ) : (
        <div className="rounded-lg border border-border overflow-hidden">
          <table className="w-full text-sm">
            <thead>
              <tr className="bg-muted/50">
                <th className="text-left px-4 py-2 font-medium">Status</th>
                <th className="text-left px-4 py-2 font-medium">Report</th>
                <th className="text-left px-4 py-2 font-medium">Findings</th>
                <th className="text-left px-4 py-2 font-medium">Triggered By</th>
                <th className="text-left px-4 py-2 font-medium">Started</th>
                <th className="text-right px-4 py-2 font-medium" />
              </tr>
            </thead>
            <tbody>
              {reports.map((r) => (
                <tr
                  key={r.report_id}
                  onClick={() => onSelect(r.report_id)}
                  className="border-t border-border hover:bg-muted/30 cursor-pointer transition-colors"
                >
                  <td className="px-4 py-3">
                    <div className="flex items-center gap-2">
                      <StatusIcon status={r.status} />
                      <span className={cn("text-xs font-medium capitalize", STATUS_COLORS[r.status])}>
                        {r.status.replace(/_/g, " ")}
                      </span>
                    </div>
                  </td>
                  <td className="px-4 py-3 font-mono text-xs text-muted-foreground">
                    {r.report_id.slice(0, 8)}...
                  </td>
                  <td className="px-4 py-3">
                    <span className={cn(
                      "font-semibold",
                      r.findings_count > 20 ? "text-red-400" : r.findings_count > 5 ? "text-amber-400" : "text-emerald-400"
                    )}>
                      {r.findings_count}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-muted-foreground text-xs">
                    {r.triggered_by ?? "—"}
                  </td>
                  <td className="px-4 py-3 text-muted-foreground text-xs">
                    {formatDate(r.started_at)}
                  </td>
                  <td className="px-4 py-3 text-right">
                    <CaretRight size={14} className="text-muted-foreground" />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

// ── Panel B + C: Report Viewer + Fix Panel ───────────────────────────────────

function AuditReportView({ reportId, onBack }: { reportId: string; onBack: () => void }) {
  const queryClient = useQueryClient();
  const [fixInstructions, setFixInstructions] = useState("");
  const [dryRun, setDryRun] = useState(true);
  const [activeTab, setActiveTab] = useState<"markdown" | "findings" | "delta">("markdown");

  const { data: report, isLoading } = useQuery({
    queryKey: ["admin-audit-report", reportId],
    queryFn: () => adminApi.sdlcAuditReport(reportId),
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === "running" || status === "fix_in_progress" ? 5_000 : false;
    },
  });

  const fixMut = useMutation({
    mutationFn: () => adminApi.sdlcTriggerFix(reportId, fixInstructions, dryRun),
    onSuccess: (res) => {
      toast.success(`Fix pipeline started: ${res.task_id.slice(0, 8)}...`);
      queryClient.invalidateQueries({ queryKey: ["admin-audit-report", reportId] });
      queryClient.invalidateQueries({ queryKey: ["admin-audit-reports"] });
    },
    onError: () => toast.error("Failed to trigger fix pipeline"),
  });

  if (isLoading || !report) {
    return (
      <div className="flex items-center justify-center py-20">
        <CircleNotch size={32} weight="bold" className="animate-spin text-primary" />
      </div>
    );
  }

  const delta = report.delta_vs_previous;
  const findingsBySeverity = [...(report.findings ?? [])].sort(
    (a, b) => (SEVERITY_ORDER[a.severity] ?? 99) - (SEVERITY_ORDER[b.severity] ?? 99)
  );

  const severityCounts: Record<string, number> = {};
  for (const f of report.findings ?? []) {
    severityCounts[f.severity] = (severityCounts[f.severity] ?? 0) + 1;
  }

  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <button
            onClick={onBack}
            className="flex items-center gap-1 px-3 py-1.5 rounded-lg text-sm bg-muted/50 hover:bg-muted transition-colors"
          >
            <ArrowLeft size={14} /> Back
          </button>
          <FileText size={20} className="text-amber-500" />
          <div>
            <h3 className="text-lg font-semibold">
              Audit Report <span className="font-mono text-sm text-muted-foreground">{reportId.slice(0, 8)}</span>
            </h3>
            <div className="flex items-center gap-2 text-xs text-muted-foreground">
              <StatusIcon status={report.status} />
              <span className={cn("capitalize", STATUS_COLORS[report.status])}>
                {report.status.replace(/_/g, " ")}
              </span>
              <span>|</span>
              <span>{formatDate(report.started_at)}</span>
              <span>|</span>
              <span>{report.findings_count} findings</span>
            </div>
          </div>
        </div>
      </div>

      {/* Severity summary bar */}
      <div className="flex flex-wrap gap-2">
        {Object.entries(severityCounts)
          .sort(([a], [b]) => (SEVERITY_ORDER[a] ?? 99) - (SEVERITY_ORDER[b] ?? 99))
          .map(([sev, count]) => (
            <div key={sev} className={cn("flex items-center gap-1.5 px-2.5 py-1 rounded text-xs font-medium", SEVERITY_COLORS[sev])}>
              {count} {sev}
            </div>
          ))}
      </div>

      {/* Delta summary */}
      {delta && (
        <div className="flex gap-3 text-xs">
          {delta.new.length > 0 && (
            <span className="px-2 py-1 rounded bg-red-500/10 text-red-400 font-medium">
              +{delta.new.length} new
            </span>
          )}
          {delta.resolved.length > 0 && (
            <span className="px-2 py-1 rounded bg-emerald-500/10 text-emerald-400 font-medium">
              -{delta.resolved.length} resolved
            </span>
          )}
          {delta.unchanged_count > 0 && (
            <span className="px-2 py-1 rounded bg-zinc-500/10 text-zinc-400 font-medium">
              {delta.unchanged_count} unchanged
            </span>
          )}
        </div>
      )}

      {/* Tabs */}
      <div className="flex gap-2 border-b border-border pb-1">
        {([
          { id: "markdown" as const, label: "Report" },
          { id: "findings" as const, label: `Findings (${report.findings_count})` },
          ...(delta ? [{ id: "delta" as const, label: "Delta" }] : []),
        ]).map((tab) => (
          <button
            key={tab.id}
            onClick={() => setActiveTab(tab.id)}
            className={cn(
              "px-3 py-1.5 rounded-t text-sm font-medium transition-colors",
              activeTab === tab.id ? "bg-amber-500/20 text-amber-500" : "text-muted-foreground hover:text-foreground"
            )}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* Tab content */}
      <div className="min-h-[300px]">
        {activeTab === "markdown" && (
          <div className="prose prose-invert prose-sm max-w-none rounded-lg bg-muted/30 p-4 overflow-auto max-h-[600px]">
            {report.markdown_report ? (
              <ReactMarkdown remarkPlugins={[remarkGfm]}>
                {report.markdown_report}
              </ReactMarkdown>
            ) : (
              <p className="text-muted-foreground italic">No markdown report available yet.</p>
            )}
          </div>
        )}

        {activeTab === "findings" && (
          <FindingsTable findings={findingsBySeverity} />
        )}

        {activeTab === "delta" && delta && (
          <DeltaView delta={delta} />
        )}
      </div>

      {/* Fix Panel */}
      {report.status === "completed" && report.findings_count > 0 && (
        <div className="border border-border rounded-lg p-4 space-y-3 bg-muted/20">
          <div className="flex items-center gap-2">
            <Wrench size={18} className="text-amber-500" />
            <h4 className="font-semibold text-sm">Fix with SDLC Agents</h4>
          </div>
          <textarea
            value={fixInstructions}
            onChange={(e) => setFixInstructions(e.target.value)}
            placeholder="Optional instructions for SDLC agents (e.g., 'Focus on security findings only, skip dead code cleanup')"
            className="w-full rounded-lg bg-background border border-border px-3 py-2 text-sm min-h-[80px] resize-y focus:outline-none focus:ring-1 focus:ring-amber-500/50"
            maxLength={5000}
          />
          <div className="flex items-center justify-between">
            <label className="flex items-center gap-2 text-sm cursor-pointer">
              <input
                type="checkbox"
                checked={dryRun}
                onChange={(e) => setDryRun(e.target.checked)}
                className="rounded border-border"
              />
              <span className="text-muted-foreground">
                Dry run <span className="text-xs">(plan only — no commits or deploys)</span>
              </span>
            </label>
            <button
              onClick={() => fixMut.mutate()}
              disabled={fixMut.isPending}
              className={cn(
                "flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-colors",
                dryRun
                  ? "bg-amber-500/20 text-amber-400 hover:bg-amber-500/30"
                  : "bg-red-500/20 text-red-400 hover:bg-red-500/30",
                fixMut.isPending && "opacity-50 cursor-not-allowed"
              )}
            >
              {fixMut.isPending ? (
                <CircleNotch size={14} weight="bold" className="animate-spin" />
              ) : (
                <Wrench size={14} weight="bold" />
              )}
              {dryRun ? "Plan Fix (Dry Run)" : "Fix & Deploy"}
            </button>
          </div>
        </div>
      )}

      {/* Fix in progress indicator */}
      {(report.status === "fix_in_progress") && (
        <div className="flex items-center gap-2 px-4 py-3 rounded-lg bg-blue-500/10 border border-blue-500/20 text-sm">
          <CircleNotch size={16} weight="bold" className="animate-spin text-blue-400" />
          <span className="text-blue-400 font-medium">Fix pipeline is running...</span>
          {report.fix_task_run_id && (
            <span className="text-xs text-muted-foreground font-mono ml-auto">
              Task: {report.fix_task_run_id.slice(0, 8)}
            </span>
          )}
        </div>
      )}

      {/* Error display */}
      {report.error_message && (
        <div className="flex items-start gap-2 px-4 py-3 rounded-lg bg-red-500/10 border border-red-500/20 text-sm">
          <XCircle size={16} weight="fill" className="text-red-400 mt-0.5 shrink-0" />
          <span className="text-red-400">{report.error_message}</span>
        </div>
      )}
    </div>
  );
}

// ── Findings Table ───────────────────────────────────────────────────────────

function FindingsTable({ findings }: { findings: AuditFinding[] }) {
  if (findings.length === 0) {
    return (
      <div className="text-center py-12 text-muted-foreground">
        <CheckCircle size={48} className="mx-auto mb-3 text-emerald-400 opacity-40" />
        <p className="text-sm">No findings — codebase is clean!</p>
      </div>
    );
  }

  return (
    <div className="rounded-lg border border-border overflow-hidden">
      <table className="w-full text-sm">
        <thead>
          <tr className="bg-muted/50">
            <th className="text-left px-3 py-2 font-medium w-24">Severity</th>
            <th className="text-left px-3 py-2 font-medium w-28">Category</th>
            <th className="text-left px-3 py-2 font-medium">File</th>
            <th className="text-left px-3 py-2 font-medium">Description</th>
          </tr>
        </thead>
        <tbody>
          {findings.map((f) => (
            <tr key={f.id} className="border-t border-border hover:bg-muted/20">
              <td className="px-3 py-2">
                <SeverityBadge severity={f.severity} />
              </td>
              <td className="px-3 py-2 text-xs text-muted-foreground">
                {f.category.replace(/_/g, " ")}
              </td>
              <td className="px-3 py-2 font-mono text-xs text-muted-foreground">
                {f.file}
                {f.line ? <span className="text-amber-400"> L{f.line}</span> : null}
              </td>
              <td className="px-3 py-2">
                <p className="text-xs">{f.description}</p>
                {f.suggestion && (
                  <p className="text-xs text-emerald-400/80 mt-0.5">
                    Suggestion: {f.suggestion}
                  </p>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

// ── Delta View ───────────────────────────────────────────────────────────────

function DeltaView({ delta }: { delta: NonNullable<AuditReportFull["delta_vs_previous"]> }) {
  return (
    <div className="space-y-6">
      {/* New findings */}
      {delta.new.length > 0 && (
        <div>
          <h4 className="text-sm font-semibold text-red-400 mb-2 flex items-center gap-1.5">
            <Warning size={14} /> New Findings ({delta.new.length})
          </h4>
          <FindingsTable findings={delta.new} />
        </div>
      )}

      {/* Resolved findings */}
      {delta.resolved.length > 0 && (
        <div>
          <h4 className="text-sm font-semibold text-emerald-400 mb-2 flex items-center gap-1.5">
            <CheckCircle size={14} /> Resolved ({delta.resolved.length})
          </h4>
          <FindingsTable findings={delta.resolved} />
        </div>
      )}

      {/* Unchanged */}
      {delta.unchanged_count > 0 && (
        <div className="text-sm text-muted-foreground px-2">
          {delta.unchanged_count} finding{delta.unchanged_count !== 1 ? "s" : ""} unchanged since previous report.
        </div>
      )}

      {/* All clear */}
      {delta.new.length === 0 && delta.resolved.length === 0 && delta.unchanged_count === 0 && (
        <div className="text-center py-8 text-muted-foreground text-sm">
          No delta data available (this may be the first audit report).
        </div>
      )}
    </div>
  );
}
