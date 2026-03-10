"use client";

import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Export,
  DownloadSimple,
  ShieldCheck,
  Trash,
  Clock,
  CheckCircle,
  CircleNotch,
  WarningCircle,
  FileJs,
  FileXls,
  FileCsv,
  Warning,
} from "@phosphor-icons/react";
import { dataExportApi } from "@/lib/api";
import { AuthenticatedLayout } from "@/components/AuthenticatedLayout";
import { useTranslation } from "@/lib/i18n";
import { cn, formatDate } from "@/lib/utils";
import { AIProfessorButton } from "@/components/AIProfessorButton";
import { AuthGuard } from "@/components/AuthGuard";
import { GlassCard, PageHeader, SectionHeader } from "@/components/ui/GlassCard";
import { toast } from "sonner";

// ── Types ───────────────────────────────────────────────────────────────

import type { ExportJob } from "@/types/api";

const SCOPES = [
  { id: "full", label: "Full Export", desc: "All user data" },
  { id: "portfolios", label: "Portfolios", desc: "Portfolios & positions" },
  { id: "trades", label: "Trades", desc: "Trade history" },
  { id: "settings", label: "Settings", desc: "User settings" },
  { id: "activity", label: "Activity", desc: "Activity log" },
];

const FORMATS = [
  { id: "json", label: "JSON", icon: FileJs },
  { id: "csv", label: "CSV (ZIP)", icon: FileCsv },
  { id: "excel", label: "Excel", icon: FileXls },
];

// ── Page ────────────────────────────────────────────────────────────────

export default function DataExportPage() {
  return (
    <AuthGuard>
      <DataExportContent />
    </AuthGuard>
  );
}

function DataExportContent() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [selectedFormat, setSelectedFormat] = useState("json");
  const [selectedScope, setSelectedScope] = useState("full");
  const [showDeleteConfirm, setShowDeleteConfirm] = useState(false);

  // ── Queries ─────────────────────────────────────────────────────────
  const { data: exportsData, isLoading } = useQuery({
    queryKey: ["data-exports"],
    queryFn: dataExportApi.listExports,
    refetchInterval: 10000,
  });

  const exports: ExportJob[] = Array.isArray(exportsData) ? exportsData : [];

  // ── Mutations ───────────────────────────────────────────────────────
  const createExportMutation = useMutation({
    mutationFn: () => dataExportApi.createExport(selectedFormat, selectedScope),
    onSuccess: () => {
      toast.success("Export started — it will be ready shortly");
      queryClient.invalidateQueries({ queryKey: ["data-exports"] });
    },
    onError: () => toast.error("Failed to create export"),
  });

  const gdprExportMutation = useMutation({
    mutationFn: () => dataExportApi.requestGdprExport(),
    onSuccess: () => {
      toast.success("GDPR data export requested");
      queryClient.invalidateQueries({ queryKey: ["data-exports"] });
    },
    onError: () => toast.error("Failed to request GDPR export"),
  });

  const deleteAccountMutation = useMutation({
    mutationFn: () => dataExportApi.requestAccountDeletion(true),
    onSuccess: () => {
      toast.success("Account deletion scheduled");
      setShowDeleteConfirm(false);
    },
    onError: () => toast.error("Failed to request account deletion"),
  });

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
          title="Data Export"
          subtitle="Download your data or manage your data privacy rights"
          actions={
            <AIProfessorButton
              concept="Data Export"
              context="Export your investment data in JSON, CSV, or Excel format. GDPR-compliant data portability and account deletion."
            />
          }
        />

        {/* Create Export */}
        <GlassCard hoverGlow={false} className="p-6 space-y-6">
          <SectionHeader title="Create Export" />

          {/* Scope */}
          <div className="space-y-2">
            <label className="text-sm font-medium text-muted-foreground">
              Scope
            </label>
            <div className="flex flex-wrap gap-2">
              {SCOPES.map((s) => (
                <button
                  key={s.id}
                  onClick={() => setSelectedScope(s.id)}
                  className={cn(
                    "px-3 py-1.5 rounded-xl border text-sm transition-colors",
                    selectedScope === s.id
                      ? "border-primary bg-primary/5 text-primary"
                      : "border-border hover:border-muted-foreground/30"
                  )}
                  title={s.desc}
                >
                  {s.label}
                </button>
              ))}
            </div>
          </div>

          {/* Format */}
          <div className="space-y-2">
            <label className="text-sm font-medium text-muted-foreground">
              Format
            </label>
            <div className="flex gap-2">
              {FORMATS.map((f) => {
                const Icon = f.icon;
                return (
                  <button
                    key={f.id}
                    onClick={() => setSelectedFormat(f.id)}
                    className={cn(
                      "flex items-center gap-1.5 px-3 py-2 rounded-xl border text-sm transition-colors",
                      selectedFormat === f.id
                        ? "border-primary bg-primary/5 text-primary"
                        : "border-border hover:border-muted-foreground/30"
                    )}
                  >
                    <Icon size={16} />
                    {f.label}
                  </button>
                );
              })}
            </div>
          </div>

          <button
            onClick={() => createExportMutation.mutate()}
            disabled={createExportMutation.isPending}
            className="btn-accent px-6 py-2.5 flex items-center gap-2 disabled:opacity-50"
          >
            {createExportMutation.isPending ? (
              <CircleNotch size={18} className="animate-spin" />
            ) : (
              <Export size={18} />
            )}
            Start Export
          </button>
        </GlassCard>

        {/* Export History */}
        <GlassCard hoverGlow={false} className="p-6 space-y-4">
          <SectionHeader title="Export History" />

          {isLoading ? (
            <div className="space-y-3">
              {Array.from({ length: 3 }).map((_, i) => (
                <div key={i} className="h-14 rounded-lg bg-muted animate-pulse" />
              ))}
            </div>
          ) : exports.length === 0 ? (
            <div className="text-center py-12 text-muted-foreground">
              <Export size={48} className="mx-auto mb-3 opacity-40" />
              <p>No exports yet</p>
              <p className="text-sm mt-1">Create an export above to get started</p>
            </div>
          ) : (
            <div className="space-y-1">
              {exports.map((job) => (
                <div key={job.job_id} className="glass-table-row flex items-center justify-between py-3 px-3 gap-4 rounded-xl">
                  <div className="min-w-0">
                    <p className="font-medium text-sm text-foreground">
                      {(job.scope || "full").charAt(0).toUpperCase() + (job.scope || "full").slice(1)} Export
                    </p>
                    <p className="text-xs text-muted-foreground mt-0.5">
                      {job.format.toUpperCase()} · {formatDate(job.created_at ?? "")}
                      {job.file_size ? ` · ${formatFileSize(job.file_size)}` : ""}
                    </p>
                  </div>
                  <div className="flex items-center gap-3 shrink-0">
                    {getStatusBadge(job.status)}
                    {job.status === "completed" && (
                      <a
                        href={`${process.env.NEXT_PUBLIC_API_URL || ""}/api/v1/data/export/${job.job_id}/download`}
                        className="btn-icon hover:bg-primary/10 hover:text-primary"
                        title="Download"
                      >
                        <DownloadSimple size={18} />
                      </a>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </GlassCard>

        {/* GDPR Section */}
        <GlassCard hoverGlow={false} className="p-6 space-y-6">
          <div className="flex items-center gap-3">
            <ShieldCheck size={24} className="text-primary" />
            <div>
              <h2 className="text-lg font-semibold text-foreground">Data Privacy (GDPR)</h2>
              <p className="text-sm text-muted-foreground">
                Exercise your data portability and erasure rights
              </p>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 stagger-in">
            {/* GDPR Full Export */}
            <div className="glass-card p-4 rounded-2xl space-y-3">
              <div className="flex items-center gap-2">
                <DownloadSimple size={20} className="text-primary" />
                <h3 className="font-medium text-sm text-foreground">Data Portability</h3>
              </div>
              <p className="text-xs text-muted-foreground">
                Request a full export of all your personal data (Article 20).
                Available in machine-readable JSON format.
              </p>
              <button
                onClick={() => gdprExportMutation.mutate()}
                disabled={gdprExportMutation.isPending}
                className="btn-accent px-4 py-2 text-sm flex items-center gap-2 disabled:opacity-50"
              >
                {gdprExportMutation.isPending ? (
                  <CircleNotch size={14} className="animate-spin" />
                ) : (
                  <ShieldCheck size={14} />
                )}
                Request Data Export
              </button>
            </div>

            {/* Account Deletion */}
            <div className="glass-card p-4 rounded-2xl space-y-3 border-destructive/30">
              <div className="flex items-center gap-2">
                <Trash size={20} className="text-destructive" />
                <h3 className="font-medium text-sm text-destructive">
                  Delete Account
                </h3>
              </div>
              <p className="text-xs text-muted-foreground">
                Permanently delete your account and all data (Article 17).
                This action cannot be undone.
              </p>
              {!showDeleteConfirm ? (
                <button
                  onClick={() => setShowDeleteConfirm(true)}
                  className="px-4 py-2 text-sm rounded-2xl border border-destructive/50 text-destructive hover:bg-destructive/10 transition-colors"
                >
                  Request Account Deletion
                </button>
              ) : (
                <div className="space-y-2">
                  <div className="flex items-start gap-2 p-2 rounded-xl bg-destructive/10 text-destructive text-xs">
                    <Warning size={14} className="mt-0.5 shrink-0" />
                    <span>
                      This will permanently delete all your portfolios, trades,
                      and personal data within 30 days. This cannot be undone.
                    </span>
                  </div>
                  <div className="flex gap-2">
                    <button
                      onClick={() => deleteAccountMutation.mutate()}
                      disabled={deleteAccountMutation.isPending}
                      className="px-4 py-1.5 text-sm rounded-2xl bg-destructive text-destructive-foreground hover:bg-destructive/90 disabled:opacity-50"
                    >
                      {deleteAccountMutation.isPending
                        ? "Deleting..."
                        : "Confirm Deletion"}
                    </button>
                    <button
                      onClick={() => setShowDeleteConfirm(false)}
                      className="px-4 py-1.5 text-sm rounded-2xl border border-border hover:bg-muted"
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              )}
            </div>
          </div>
        </GlassCard>
      </div>
    </AuthenticatedLayout>
  );
}
