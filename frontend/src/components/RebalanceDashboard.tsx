"use client";

import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  ArrowsClockwise,
  TrendUp,
  TrendDown,
  CheckCircle,
  XCircle,
  Clock,
  WarningCircle,
  Eye,
  ShieldCheck,
  ArrowRight,
  Play,
} from "@phosphor-icons/react";
import { brokerApi } from "@/lib/api";
import { formatCurrency, formatPercent, cn } from "@/lib/utils";
import { toast } from "sonner";

interface ApiError {
  response?: {
    status?: number;
    data?: { detail?: string };
  };
  message?: string;
}

interface RebalanceAction {
  id: number;
  status: string;
  action_type: string;
  old_ticker?: string;
  new_ticker?: string;
  old_weight?: number;
  new_weight?: number;
  drift_amount?: number;
  trade_value?: number;
  shares_traded?: number;
  trigger_type?: string;
  mode_used?: string;
  created_at?: string;
  reason?: string;
}

interface RebalanceDashboardProps {
  portfolioId: number;
  portfolioName: string;
}

const STATUS_STYLES: Record<string, { bg: string; text: string; label: string }> = {
  planned: { bg: "bg-blue-500/20", text: "text-blue-500", label: "Planned" },
  pending_approval: { bg: "bg-amber-500/20", text: "text-amber-500", label: "Needs Approval" },
  pending_execution: { bg: "bg-purple-500/20", text: "text-purple-500", label: "Executing" },
  approved: { bg: "bg-green-500/20", text: "text-green-500", label: "Approved" },
  executed: { bg: "bg-green-500/20", text: "text-green-500", label: "Executed" },
  completed: { bg: "bg-green-500/20", text: "text-green-500", label: "Completed" },
  failed: { bg: "bg-red-500/20", text: "text-red-500", label: "Failed" },
  cancelled: { bg: "bg-muted", text: "text-muted-foreground", label: "Cancelled" },
};

const ACTION_LABELS: Record<string, string> = {
  resize: "Resize Position",
  substitute: "Substitute",
  close_to_cash: "Close to Cash",
  add_position: "Add Position",
};

export function RebalanceDashboard({ portfolioId, portfolioName }: RebalanceDashboardProps) {
  const queryClient = useQueryClient();
  const [activeTab, setActiveTab] = useState<"drift" | "history">("drift");

  // Drift analysis query
  const {
    data: analysis,
    isLoading: loadingAnalysis,
    refetch: refetchAnalysis,
    isFetching: fetchingAnalysis,
  } = useQuery({
    queryKey: ["rebalance-analysis", portfolioId],
    queryFn: () => brokerApi.rebalanceAnalysis(portfolioId),
  });

  // History query
  const { data: history, isLoading: loadingHistory } = useQuery({
    queryKey: ["rebalance-history", portfolioId],
    queryFn: () => brokerApi.rebalanceHistory(portfolioId),
  });

  // Execute mutation
  const executeMutation = useMutation({
    mutationFn: () => brokerApi.rebalanceExecute(portfolioId),
    onSuccess: (data) => {
      if (data.halted) {
        toast.error(data.reason || "Rebalancing halted — kill switch is active");
      } else if (data.actions_total === 0) {
        toast.info("No rebalance needed — portfolio is within tolerance");
      } else {
        toast.success(`Rebalance complete: ${data.executed} executed, ${data.saved} saved`);
      }
      queryClient.invalidateQueries({ queryKey: ["rebalance-analysis", portfolioId] });
      queryClient.invalidateQueries({ queryKey: ["rebalance-history", portfolioId] });
    },
    onError: (err: ApiError) => toast.error(err?.response?.data?.detail || "Rebalance failed"),
  });

  // Approve / Reject mutations
  const approveMutation = useMutation({
    mutationFn: (actionId: number) => brokerApi.rebalanceApprove(actionId),
    onSuccess: () => {
      toast.success("Action approved");
      queryClient.invalidateQueries({ queryKey: ["rebalance-history", portfolioId] });
    },
    onError: (err: ApiError) => toast.error(err?.response?.data?.detail || "Failed to approve"),
  });

  const rejectMutation = useMutation({
    mutationFn: (actionId: number) => brokerApi.rebalanceReject(actionId),
    onSuccess: () => {
      toast.success("Action rejected");
      queryClient.invalidateQueries({ queryKey: ["rebalance-history", portfolioId] });
    },
    onError: (err: ApiError) => toast.error(err?.response?.data?.detail || "Failed to reject"),
  });

  const pendingApprovals = (history?.actions || []).filter(
    (a) => a.status === "pending_approval"
  );

  return (
    <div className="space-y-6">
      {/* Header + quick stats */}
      <div className="bg-card border rounded-xl p-6">
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-3">
            <ArrowsClockwise size={24} weight="duotone" className="text-primary" />
            <div>
              <h3 className="text-lg font-semibold">Rebalancing Dashboard</h3>
              <p className="text-sm text-muted-foreground">{portfolioName}</p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={() => refetchAnalysis()}
              disabled={fetchingAnalysis}
              className="px-3 py-1.5 text-sm bg-muted hover:bg-muted/80 rounded-lg flex items-center gap-2 transition-colors disabled:opacity-50"
            >
              <Eye size={14} />
              {fetchingAnalysis ? "Analyzing..." : "Refresh Analysis"}
            </button>
            <button
              onClick={() => executeMutation.mutate()}
              disabled={executeMutation.isPending || !analysis?.needs_rebalance}
              className="px-4 py-1.5 text-sm bg-primary text-primary-foreground hover:bg-primary/90 rounded-lg flex items-center gap-2 font-medium transition-colors disabled:opacity-50"
            >
              <Play size={14} weight="fill" />
              {executeMutation.isPending ? "Executing..." : "Run Rebalance"}
            </button>
          </div>
        </div>

        {/* Quick stat cards */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          <div className="bg-muted/50 rounded-lg p-3">
            <p className="text-xs text-muted-foreground">Max Drift</p>
            <p className={cn(
              "text-lg font-semibold",
              analysis?.needs_rebalance ? "text-amber-500" : "text-green-500"
            )}>
              {loadingAnalysis ? "—" : formatPercent(analysis?.max_drift || 0)}
            </p>
          </div>
          <div className="bg-muted/50 rounded-lg p-3">
            <p className="text-xs text-muted-foreground">Needs Rebalance</p>
            <p className={cn(
              "text-lg font-semibold",
              analysis?.needs_rebalance ? "text-amber-500" : "text-green-500"
            )}>
              {loadingAnalysis ? "—" : analysis?.needs_rebalance ? "Yes" : "No"}
            </p>
          </div>
          <div className="bg-muted/50 rounded-lg p-3">
            <p className="text-xs text-muted-foreground">Proposed Actions</p>
            <p className="text-lg font-semibold">
              {loadingAnalysis ? "—" : analysis?.actions?.length || 0}
            </p>
          </div>
          <div className="bg-muted/50 rounded-lg p-3">
            <p className="text-xs text-muted-foreground">Pending Approvals</p>
            <p className={cn(
              "text-lg font-semibold",
              pendingApprovals.length > 0 ? "text-amber-500" : ""
            )}>
              {loadingHistory ? "—" : pendingApprovals.length}
            </p>
          </div>
        </div>
      </div>

      {/* Pending approvals banner */}
      {pendingApprovals.length > 0 && (
        <div className="bg-amber-500/10 border border-amber-500/30 rounded-xl p-4">
          <div className="flex items-center gap-2 mb-3">
            <WarningCircle size={20} weight="fill" className="text-amber-500" />
            <span className="font-medium text-amber-500 text-sm">
              {pendingApprovals.length} action{pendingApprovals.length > 1 ? "s" : ""} awaiting approval
            </span>
          </div>
          <div className="space-y-2">
            {pendingApprovals.map((a) => (
              <div key={a.id} className="flex items-center justify-between bg-card rounded-lg p-3">
                <div className="flex items-center gap-3">
                  <span className="font-semibold text-sm">
                    {a.old_ticker || a.new_ticker}
                  </span>
                  <span className="text-xs text-muted-foreground">
                    {ACTION_LABELS[a.action_type || ""] || a.action_type}
                  </span>
                  {a.drift_amount != null && (
                    <span className={cn(
                      "text-xs font-mono",
                      (a.drift_amount ?? 0) > 0 ? "text-red-500" : "text-green-500"
                    )}>
                      {(a.drift_amount ?? 0) > 0 ? "+" : ""}{((a.drift_amount ?? 0) * 100).toFixed(2)}%
                    </span>
                  )}
                  {a.trade_value != null && (
                    <span className="text-xs text-muted-foreground">
                      ≈ {formatCurrency(a.trade_value ?? 0)}
                    </span>
                  )}
                </div>
                <div className="flex gap-2">
                  <button
                    onClick={() => approveMutation.mutate(a.id)}
                    disabled={approveMutation.isPending}
                    className="px-3 py-1 text-xs bg-green-500/20 text-green-500 hover:bg-green-500/30 rounded-lg font-medium transition-colors"
                  >
                    <CheckCircle size={14} weight="bold" className="inline mr-1" />
                    Approve
                  </button>
                  <button
                    onClick={() => rejectMutation.mutate(a.id)}
                    disabled={rejectMutation.isPending}
                    className="px-3 py-1 text-xs bg-red-500/20 text-red-500 hover:bg-red-500/30 rounded-lg font-medium transition-colors"
                  >
                    <XCircle size={14} weight="bold" className="inline mr-1" />
                    Reject
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Tabs */}
      <div className="flex gap-1 bg-muted/50 p-1 rounded-lg w-fit">
        {(["drift", "history"] as const).map((tab) => (
          <button
            key={tab}
            onClick={() => setActiveTab(tab)}
            className={cn(
              "px-4 py-1.5 rounded-md text-sm font-medium transition-colors capitalize",
              activeTab === tab
                ? "bg-background text-foreground shadow-sm"
                : "text-muted-foreground hover:text-foreground"
            )}
          >
            {tab === "drift" ? "Drift Analysis" : "History"}
          </button>
        ))}
      </div>

      {/* Drift Analysis tab */}
      {activeTab === "drift" && (
        <div className="bg-card border rounded-xl overflow-hidden">
          {loadingAnalysis ? (
            <div className="p-8 text-center text-muted-foreground animate-pulse">
              Analyzing portfolio drift...
            </div>
          ) : !analysis?.actions?.length ? (
            <div className="p-8 text-center text-muted-foreground">
              <ShieldCheck size={32} className="mx-auto mb-2 text-green-500" />
              <p className="font-medium">Portfolio is balanced</p>
              <p className="text-sm mt-1">
                {analysis?.max_drift
                  ? `Maximum drift: ${formatPercent(analysis.max_drift)} (within threshold)`
                  : "No active rebalancing preferences or positions found"}
              </p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="text-xs text-muted-foreground border-b">
                  <tr>
                    <th className="text-left py-3 px-4">Symbol</th>
                    <th className="text-left py-3 px-4">Action</th>
                    <th className="text-right py-3 px-4">Current %</th>
                    <th className="text-right py-3 px-4">Target %</th>
                    <th className="text-right py-3 px-4">Drift</th>
                    <th className="text-right py-3 px-4">Trade Value</th>
                    <th className="text-right py-3 px-4">Shares</th>
                    <th className="text-left py-3 px-4">Status</th>
                  </tr>
                </thead>
                <tbody>
                  {analysis.actions.map((rawA, i: number) => {
                    const a = rawA as unknown as RebalanceAction;
                    const driftPct = (a.drift_amount || 0) * 100;
                    return (
                      <tr key={i} className="border-b border-muted hover:bg-muted/30 transition-colors">
                        <td className="py-3 px-4 font-semibold">
                          {a.old_ticker || a.new_ticker || "—"}
                        </td>
                        <td className="py-3 px-4">
                          <span className={cn(
                            "px-2 py-0.5 rounded text-xs font-medium",
                            a.action_type === "add_position" ? "bg-green-500/20 text-green-500" :
                            a.action_type === "close_to_cash" ? "bg-red-500/20 text-red-500" :
                            "bg-blue-500/20 text-blue-500"
                          )}>
                            {ACTION_LABELS[a.action_type] || a.action_type}
                          </span>
                        </td>
                        <td className="text-right py-3 px-4 font-mono text-xs">
                          {((a.old_weight || 0) * 100).toFixed(2)}%
                        </td>
                        <td className="text-right py-3 px-4 font-mono text-xs">
                          {((a.new_weight || 0) * 100).toFixed(2)}%
                        </td>
                        <td className="text-right py-3 px-4">
                          {/* Drift bar visualization */}
                          <div className="flex items-center justify-end gap-2">
                            <div className="w-16 h-2 bg-muted rounded-full overflow-hidden">
                              <div
                                className={cn(
                                  "h-full rounded-full",
                                  driftPct > 0 ? "bg-red-500" : "bg-green-500"
                                )}
                                style={{
                                  width: `${Math.min(Math.abs(driftPct) * 5, 100)}%`,
                                }}
                              />
                            </div>
                            <span className={cn(
                              "font-mono text-xs w-16 text-right",
                              driftPct > 0 ? "text-red-500" : "text-green-500"
                            )}>
                              {driftPct > 0 ? "+" : ""}{driftPct.toFixed(2)}%
                            </span>
                          </div>
                        </td>
                        <td className="text-right py-3 px-4 text-xs">
                          {a.trade_value ? formatCurrency(a.trade_value) : "—"}
                        </td>
                        <td className="text-right py-3 px-4 font-mono text-xs">
                          {a.shares_traded ? a.shares_traded.toFixed(2) : "—"}
                        </td>
                        <td className="py-3 px-4">
                          {(() => {
                            const s = STATUS_STYLES[a.status] ?? STATUS_STYLES.planned!;
                            return (
                              <span className={cn("px-2 py-0.5 rounded-full text-xs font-medium", s.bg, s.text)}>
                                {s.label}
                              </span>
                            );
                          })()}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
              <div className="p-3 border-t text-xs text-muted-foreground flex items-center justify-between">
                <span>
                  {analysis.actions.length} action{analysis.actions.length !== 1 ? "s" : ""} · Total trade value: {formatCurrency(analysis.total_trade_value || 0)}
                </span>
              </div>
            </div>
          )}
        </div>
      )}

      {/* History tab */}
      {activeTab === "history" && (
        <div className="bg-card border rounded-xl overflow-hidden">
          {loadingHistory ? (
            <div className="p-8 text-center text-muted-foreground animate-pulse">
              Loading history...
            </div>
          ) : !history?.actions?.length ? (
            <div className="p-8 text-center text-muted-foreground">
              <Clock size={32} className="mx-auto mb-2" />
              <p className="font-medium">No rebalancing history</p>
              <p className="text-sm mt-1">
                Run a rebalance analysis and execute to see past actions.
              </p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="text-xs text-muted-foreground border-b">
                  <tr>
                    <th className="text-left py-3 px-4">Date</th>
                    <th className="text-left py-3 px-4">Trigger</th>
                    <th className="text-left py-3 px-4">Mode</th>
                    <th className="text-left py-3 px-4">Action</th>
                    <th className="text-left py-3 px-4">Symbol</th>
                    <th className="text-right py-3 px-4">Drift</th>
                    <th className="text-right py-3 px-4">Value</th>
                    <th className="text-left py-3 px-4">Status</th>
                    <th className="text-left py-3 px-4">Reason</th>
                  </tr>
                </thead>
                <tbody>
                  {(history.actions ?? []).map((a) => {
                    const s = STATUS_STYLES[a.status || ""] ?? STATUS_STYLES.planned!;
                    return (
                      <tr key={a.id} className="border-b border-muted hover:bg-muted/30 transition-colors">
                        <td className="py-3 px-4 text-xs text-muted-foreground whitespace-nowrap">
                          {a.created_at ? new Date(a.created_at).toLocaleDateString() : "—"}
                        </td>
                        <td className="py-3 px-4 capitalize text-xs">{a.trigger_type}</td>
                        <td className="py-3 px-4 text-xs">
                          <span className="capitalize">{(a.mode_used || "").replace("_", "-")}</span>
                        </td>
                        <td className="py-3 px-4">
                          <span className="text-xs">{ACTION_LABELS[a.action_type || ""] || a.action_type}</span>
                        </td>
                        <td className="py-3 px-4 font-semibold text-xs">
                          {a.old_ticker && a.new_ticker && a.old_ticker !== a.new_ticker ? (
                            <span className="flex items-center gap-1">
                              {a.old_ticker} <ArrowRight size={10} /> {a.new_ticker}
                            </span>
                          ) : (
                            a.old_ticker || a.new_ticker || "—"
                          )}
                        </td>
                        <td className="text-right py-3 px-4 font-mono text-xs">
                          {a.drift_amount != null
                            ? `${(a.drift_amount ?? 0) > 0 ? "+" : ""}${((a.drift_amount ?? 0) * 100).toFixed(2)}%`
                            : "—"}
                        </td>
                        <td className="text-right py-3 px-4 text-xs">
                          {a.trade_value ? formatCurrency(a.trade_value ?? 0) : "—"}
                        </td>
                        <td className="py-3 px-4">
                          <span className={cn("px-2 py-0.5 rounded-full text-xs font-medium", s.bg, s.text)}>
                            {s.label}
                          </span>
                        </td>
                        <td className="py-3 px-4 text-xs text-muted-foreground max-w-[200px] truncate" title={a.reason ?? undefined}>
                          {a.reason || "—"}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
              <div className="p-3 border-t text-xs text-muted-foreground">
                Showing {(history.actions ?? []).length} of {(history as Record<string, unknown>).count as number ?? 0} actions
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
