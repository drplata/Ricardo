"use client";

import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  FileText,
  DownloadSimple,
  ChartBar,
  Receipt,
  Clock,
  CheckCircle,
  CircleNotch,
  WarningCircle,
  FilePdf,
  FileXls,
  FileHtml,
  FileJs,
  ChartPie,
  TrendUp,
  ShieldCheck,
  ListBullets,
} from "@phosphor-icons/react";
import { reportsApi, portfolioApi, useAuthStore, api } from "@/lib/api";
import { ReportType, ReportSummary } from "@/types/api";
import { AuthenticatedLayout } from "@/components/AuthenticatedLayout";
import { useTranslation } from "@/lib/i18n";
import { cn, formatDate } from "@/lib/utils";
import { AIProfessorButton } from "@/components/AIProfessorButton";
import { AuthGuard } from "@/components/AuthGuard";
import { EmptyState } from "@/components/ui/EmptyState";
import { PageHeader, SectionHeader } from "@/components/ui/GlassCard";
import { toast } from "sonner";

// ── Types ───────────────────────────────────────────────────────────────

type ReportJob = ReportSummary;

interface ReportPortfolio {
  id: string;
  name: string;
}

interface ReportFormat {
  id: string;
  name: string;
}

const FORMAT_ICONS: Record<string, typeof FileText> = {
  pdf: FilePdf,
  excel: FileXls,
  html: FileHtml,
  json: FileJs,
};

const REPORT_ICONS: Record<string, typeof FileText> = {
  portfolio_summary: ChartPie,
  performance: TrendUp,
  tax_report: Receipt,
  trading_activity: ListBullets,
  holdings: ChartBar,
  risk: ShieldCheck,
};

// ── Page ────────────────────────────────────────────────────────────────

export default function ReportsPage() {
  return (
    <AuthGuard>
      <ReportsContent />
    </AuthGuard>
  );
}

function ReportsContent() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [selectedType, setSelectedType] = useState<string>("");
  const [selectedFormat, setSelectedFormat] = useState<string>("html");
  const [selectedPortfolio, setSelectedPortfolio] = useState<string>("");

  // ── Queries ─────────────────────────────────────────────────────────
  const { data: reportTypesData, isLoading: loadingTypes } = useQuery({
    queryKey: ["report-types"],
    queryFn: reportsApi.types,
  });

  const { data: portfoliosData } = useQuery({
    queryKey: ["portfolios"],
    queryFn: portfolioApi.list,
  });

  const { data: reportsData, isLoading: loadingReports } = useQuery({
    queryKey: ["reports-list"],
    queryFn: reportsApi.list,
    refetchInterval: 10000, // Poll for status updates
  });

  const reportTypes: ReportType[] = reportTypesData?.report_types || [];
  const formats = reportTypesData?.formats || [];
  const portfolios = portfoliosData?.portfolios || [];
  const reports: ReportJob[] = reportsData?.reports || [];

  // ── Generate Report ─────────────────────────────────────────────────
  const generateMutation = useMutation({
    mutationFn: () =>
      reportsApi.generate(selectedType, selectedPortfolio, selectedFormat),
    onSuccess: (data) => {
      const isReady = data?.status === "completed";
      toast.success(
        isReady ? "Report ready — click download to save" : "Report generation started"
      );
      queryClient.invalidateQueries({ queryKey: ["reports-list"] });
      setSelectedType("");
    },
    onError: () => {
      toast.error("Failed to generate report");
    },
  });

  // ── Helpers ─────────────────────────────────────────────────────────
  const getStatusBadge = (status: string) => {
    switch (status) {
      case "completed":
        return (
          <span className="glass-badge-green inline-flex items-center gap-1">
            <CheckCircle size={12} weight="fill" /> Completed
          </span>
        );
      case "processing":
        return (
          <span className="glass-badge-purple inline-flex items-center gap-1">
            <CircleNotch size={12} className="animate-spin" /> Processing
          </span>
        );
      case "failed":
        return (
          <span className="glass-badge-red inline-flex items-center gap-1">
            <WarningCircle size={12} weight="fill" /> Failed
          </span>
        );
      default:
        return (
          <span className="glass-badge-muted inline-flex items-center gap-1">
            <Clock size={12} /> {status}
          </span>
        );
    }
  };

  const formatFileSize = (bytes?: number) => {
    if (!bytes) return "—";
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  };

  return (
    <AuthenticatedLayout>
      <div className="max-w-5xl mx-auto space-y-8 py-8 px-4">
        {/* Header */}
        <PageHeader
          title="Reports"
          subtitle="Generate detailed portfolio reports in multiple formats"
          actions={
            <AIProfessorButton
              concept="Reports"
              context="Generate and download portfolio reports including performance, tax, holdings, and risk analysis"
            />
          }
        />

        {/* Generate Report Card */}
        <div className="glass-card rounded-2xl p-6 space-y-6">
          <SectionHeader title="Generate New Report" />

          {/* Report Type Selection */}
          <div className="space-y-3">
            <label className="text-sm font-medium text-muted-foreground">
              Report Type
            </label>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 stagger-in">
              {loadingTypes
                ? Array.from({ length: 6 }).map((_, i) => (
                    <div
                      key={i}
                      className="h-20 rounded-2xl bg-muted shimmer"
                    />
                  ))
                : reportTypes.map((rt) => {
                    const Icon = REPORT_ICONS[rt.id || ""] || FileText;
                    return (
                      <button
                        key={rt.id}
                        onClick={() => setSelectedType(rt.id || "")}
                        className={cn(
                          "flex items-start gap-3 p-4 rounded-2xl text-left transition-all duration-200",
                          selectedType === rt.id
                            ? "glass-card border-primary bg-primary/10"
                            : "glass-card hover:border-muted-foreground/30"
                        )}
                      >
                        <Icon
                          size={24}
                          className={cn(
                            "mt-0.5 shrink-0",
                            selectedType === rt.id
                              ? "text-primary"
                              : "text-muted-foreground"
                          )}
                        />
                        <div>
                          <p className="font-medium text-sm">{rt.name}</p>
                          <p className="text-xs text-muted-foreground mt-0.5">
                            {rt.description}
                          </p>
                        </div>
                      </button>
                    );
                  })}
            </div>
          </div>

          {/* Portfolio & Format Selection */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="space-y-2">
              <label className="text-sm font-medium text-muted-foreground">
                Portfolio (optional)
              </label>
              <select
                value={selectedPortfolio}
                onChange={(e) => setSelectedPortfolio(e.target.value)}
                className="w-full glass-input"
              >
                <option value="">All Portfolios</option>
                {portfolios.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-2">
              <label className="text-sm font-medium text-muted-foreground">
                Format
              </label>
              <div className="flex gap-2">
                {formats.map((f) => {
                  const Icon = FORMAT_ICONS[f] || FileText;
                  return (
                    <button
                      key={f}
                      onClick={() => setSelectedFormat(f)}
                      className={cn(
                        "flex items-center gap-1.5 px-3 py-2 rounded-xl text-sm transition-all duration-200",
                        selectedFormat === f
                          ? "glass-card border-primary bg-primary/10 text-primary"
                          : "glass-card hover:border-muted-foreground/30"
                      )}
                    >
                      <Icon size={16} />
                      {f.toUpperCase()}
                    </button>
                  );
                })}
              </div>
            </div>
          </div>

          {/* Generate Button */}
          <button
            onClick={() => generateMutation.mutate()}
            disabled={!selectedType || generateMutation.isPending}
            className="btn-accent px-6 py-2.5 flex items-center gap-2 disabled:opacity-50"
          >
            {generateMutation.isPending ? (
              <CircleNotch size={18} className="animate-spin" />
            ) : (
              <FileText size={18} />
            )}
            Generate Report
          </button>
        </div>

        {/* Report History */}
        <div className="glass-card rounded-2xl p-6 space-y-4">
          <SectionHeader title="Report History" />

          {loadingReports ? (
            <div className="space-y-3">
              {Array.from({ length: 3 }).map((_, i) => (
                <div
                  key={i}
                  className="h-16 rounded-2xl bg-muted shimmer"
                />
              ))}
            </div>
          ) : reports.length === 0 ? (
            <EmptyState
              icon={<FileText size={40} />}
              title="No reports generated"
              description="Generate a report to get detailed insights about your portfolio performance. Select a report type above to get started."
            />
          ) : (
            <div className="divide-y divide-border">
              {reports.map((report: ReportJob) => {
                const Icon =
                  REPORT_ICONS[report.report_type] || FileText;
                const FormatIcon =
                  FORMAT_ICONS[report.format || ""] || FileText;
                return (
                  <div
                    key={report.job_id}
                    className="glass-table-row flex items-center justify-between py-4 gap-4 rounded-xl px-3"
                  >
                    <div className="flex items-center gap-3 min-w-0">
                      <Icon
                        size={24}
                        className="text-muted-foreground shrink-0"
                      />
                      <div className="min-w-0">
                        <p className="font-medium text-sm truncate">
                          {report.report_type
                            .replace(/_/g, " ")
                            .replace(/\b\w/g, (c) => c.toUpperCase())}
                        </p>
                        <div className="flex items-center gap-2 text-xs text-muted-foreground mt-0.5">
                          <FormatIcon size={12} />
                          <span className="uppercase">
                            {report.format}
                          </span>
                          <span>·</span>
                          <span>
                            {formatDate(report.created_at)}
                          </span>
                          {report.file_size && (
                            <>
                              <span>·</span>
                              <span>
                                {formatFileSize(report.file_size)}
                              </span>
                            </>
                          )}
                        </div>
                      </div>
                    </div>

                    <div className="flex items-center gap-3 shrink-0">
                      {getStatusBadge(report.status)}
                      {(report.status === "completed" || report.status === "pending") && (
                        <button
                          onClick={async () => {
                            try {
                              const response = await api.get(`/reports/${report.job_id}/download`, {
                                responseType: "blob",
                              });
                              const url = window.URL.createObjectURL(new Blob([response.data]));
                              const link = document.createElement("a");
                              link.href = url;
                              const ext = report.format === "excel" ? "xlsx" : (report.format || "html");
                              link.download = `${report.report_type}_report.${ext}`;
                              document.body.appendChild(link);
                              link.click();
                              link.remove();
                              window.URL.revokeObjectURL(url);
                              queryClient.invalidateQueries({ queryKey: ["reports-list"] });
                            } catch {
                              toast.error("Failed to download report");
                            }
                          }}
                          className="btn-icon hover:bg-primary/10 hover:text-primary"
                          title="Download"
                        >
                          <DownloadSimple size={18} />
                        </button>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>
    </AuthenticatedLayout>
  );
}
