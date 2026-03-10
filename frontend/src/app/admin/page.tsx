"use client";

import { useState, useEffect, Fragment } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Users,
  ChartBar,
  Lightning,
  Brain,
  Database,
  ShieldStar,
  CircleNotch,
  ArrowClockwise,
  CheckCircle,
  Warning,
  XCircle,
  Megaphone,
  Flag,
  CreditCard,
  Scroll,
  CurrencyDollar,
  Robot,
  Eye,
  Gear,
  CaretRight,
  ArrowLeft,
  MagnifyingGlass,
} from "@phosphor-icons/react";
import { adminApi } from "@/lib/api";
import type { AdminUserResponse, AdminAlert, FeatureFlag, Banner, AuditLog, CostSummaryResponse, CostDailyResponse, CostVsRevenueResponse, CostByProviderResponse, SDLCAgentSummary, SDLCTaskRunSummary, SDLCAgentRunDetail, SDLCProcessingRun, AIAvailableModels } from "@/types/api";
import { cn } from "@/lib/utils";
import { AuditDashboard } from "@/components/admin/AuditDashboard";
import { AuthenticatedLayout } from "@/components/AuthenticatedLayout";
import { AuthGuard } from "@/components/AuthGuard";
import { PageHeader, GlassCard, SectionHeader } from "@/components/ui/GlassCard";
import { useTranslation } from "@/lib/i18n";
import { toast } from "sonner";

interface ApiError {
  response?: { data?: { detail?: string } };
  message?: string;
}

/** Safely coerce any value to a number — handles strings, null, undefined, Decimal. */
const n = (v: unknown): number => {
  const num = Number(v);
  return Number.isFinite(num) ? num : 0;
};

type Tab = "overview" | "users" | "ai" | "data" | "alerts" | "flags" | "banners" | "audit" | "billing" | "costs" | "sdlc";

export default function AdminPage() {
  const [activeTab, setActiveTab] = useState<Tab>("overview");
  const queryClient = useQueryClient();
  const { t } = useTranslation();

  const tabs: { id: Tab; label: string; icon: React.ElementType }[] = [
    { id: "overview", label: "Overview", icon: ChartBar },
    { id: "users", label: "Users", icon: Users },
    { id: "ai", label: "AI Providers", icon: Brain },
    { id: "data", label: "Data Providers", icon: Database },
    { id: "alerts", label: "Alerts", icon: Warning },
    { id: "flags", label: "Feature Flags", icon: Flag },
    { id: "banners", label: "Banners", icon: Megaphone },
    { id: "sdlc", label: "SDLC Agents", icon: Robot },
    { id: "costs", label: "Costs", icon: CurrencyDollar },
    { id: "billing", label: "Billing", icon: CreditCard },
    { id: "audit", label: "Audit Logs", icon: Scroll },
  ];

  return (
    <AuthGuard requireAdmin>
    <AuthenticatedLayout titleKey="admin.title">
        <div className="max-w-7xl mx-auto">
          {/* Header */}
          <PageHeader
            title={t("admin.title")}
            subtitle="Platform management & monitoring"
            actions={
              <div className="p-3 bg-amber-500/10 rounded-2xl">
                <ShieldStar size={28} weight="fill" className="text-amber-500" />
              </div>
            }
          />

          {/* Tabs */}
          <div className="flex flex-wrap gap-2 mb-6 border-b border-border/50 pb-4">
            {tabs.map((tab) => {
              const Icon = tab.icon;
              return (
                <button
                  key={tab.id}
                  onClick={() => setActiveTab(tab.id)}
                  className={cn(
                    "flex items-center gap-2 px-4 py-2 rounded-xl text-sm font-medium transition-all",
                    activeTab === tab.id
                      ? "btn-accent"
                      : "glass-card hover:scale-[1.02]"
                  )}
                >
                  <Icon size={16} weight={activeTab === tab.id ? "fill" : "regular"} />
                  {tab.label}
                </button>
              );
            })}
          </div>

          {/* Tab Content */}
          {activeTab === "overview" && <OverviewTab />}
          {activeTab === "users" && <UsersTab />}
          {activeTab === "ai" && <AIProvidersTab />}
          {activeTab === "data" && <DataProvidersTab />}
          {activeTab === "alerts" && <AlertsTab />}
          {activeTab === "flags" && <FeatureFlagsTab />}
          {activeTab === "banners" && <BannersTab />}
          {activeTab === "sdlc" && <SDLCTab />}
          {activeTab === "costs" && <CostsTab />}
          {activeTab === "billing" && <BillingTab />}
          {activeTab === "audit" && <AuditTab />}
        </div>
    </AuthenticatedLayout>
    </AuthGuard>
  );
}

/* ── Overview Tab ── */
function OverviewTab() {
  const { data: stats, isLoading } = useQuery({
    queryKey: ["admin-stats"],
    queryFn: adminApi.systemStats,
  });
  const { data: health } = useQuery({
    queryKey: ["admin-health"],
    queryFn: adminApi.systemHealth,
  });
  const { data: aiData } = useQuery({
    queryKey: ["admin-ai-usage"],
    queryFn: () => adminApi.aiUsage(7),
  });

  if (isLoading) return <Loading />;

  return (
    <div className="space-y-6">
      {/* Stats Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4 stagger-in">
        <StatCard label="Total Users" value={stats?.users?.total || 0} icon={Users} />
        <StatCard label="Active Users" value={stats?.users?.active || 0} icon={CheckCircle} color="text-green-500" />
        <StatCard label="New Today" value={stats?.users?.new_today || 0} icon={Lightning} color="text-amber-500" />
        <StatCard label="Orders Today" value={stats?.orders?.today || 0} icon={ChartBar} color="text-blue-500" />
      </div>

      {/* Health Status */}
      <GlassCard className="p-6" hoverGlow={false}>
        <SectionHeader title="System Health" />
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          {health?.components && Object.entries(health.components).map(([name, comp]) => (
            <div key={name} className="flex items-center gap-2">
              {comp.status === "healthy" ? (
                <CheckCircle size={18} weight="fill" className="text-green-500" />
              ) : (
                <XCircle size={18} weight="fill" className="text-red-500" />
              )}
              <span className="text-sm capitalize">{name}</span>
              <span className={cn("text-xs", comp.status === "healthy" ? "text-green-500" : "text-red-500")}>
                {comp.status}
              </span>
            </div>
          ))}
        </div>
      </GlassCard>

      {/* AI Usage Summary */}
      {aiData?.totals && (
        <GlassCard className="p-6" hoverGlow={false}>
          <SectionHeader title="AI Usage (7 days)" />
          <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
            <div>
              <p className="text-xs text-muted-foreground">Requests</p>
              <p className="text-lg font-bold">{aiData.totals.requests}</p>
            </div>
            <div>
              <p className="text-xs text-muted-foreground">Success Rate</p>
              <p className="text-lg font-bold">
                {aiData.totals.requests ? (n(aiData.totals.successful) / n(aiData.totals.requests) * 100).toFixed(1) : 0}%
              </p>
            </div>
            <div>
              <p className="text-xs text-muted-foreground">Fallbacks</p>
              <p className="text-lg font-bold">{aiData.totals.fallbacks}</p>
            </div>
            <div>
              <p className="text-xs text-muted-foreground">Tokens Used</p>
              <p className="text-lg font-bold">{n(aiData.totals.tokens_used).toLocaleString()}</p>
            </div>
            <div>
              <p className="text-xs text-muted-foreground">Est. Cost</p>
              <p className="text-lg font-bold">${n(aiData.totals.estimated_cost_usd).toFixed(2)}</p>
            </div>
          </div>
        </GlassCard>
      )}
    </div>
  );
}

/* ── Users Tab ── */
function UsersTab() {
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [editingUser, setEditingUser] = useState<AdminUserResponse | null>(null);
  const queryClient = useQueryClient();

  // Debounce search input by 300ms to avoid firing API on every keystroke
  useEffect(() => {
    const timer = setTimeout(() => setDebouncedSearch(search), 300);
    return () => clearTimeout(timer);
  }, [search]);

  const { data, isLoading } = useQuery({
    queryKey: ["admin-users", page, debouncedSearch],
    queryFn: () => adminApi.listUsers(page, 20, debouncedSearch || undefined),
  });

  const updateUserMut = useMutation({
    mutationFn: ({ id, data }: { id: string; data: { role?: string; is_active?: boolean } }) =>
      adminApi.updateUser(id, data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin-users"] });
      toast.success("User updated");
      setEditingUser(null);
    },
    onError: () => toast.error("Failed to update user"),
  });

  return (
    <div className="space-y-4">
      <input
        type="text"
        placeholder="Search users..."
        aria-label="Search users"
        className="glass-input w-full max-w-md"
        value={search}
        onChange={(e) => { setSearch(e.target.value); setPage(1); }}
      />
      {isLoading ? <Loading /> : (
        <>
          <div className="overflow-x-auto">
            <table className="w-full">
              <thead>
                <tr className="border-b border-border/50 bg-muted/30 backdrop-blur-sm">
                  <th className="text-left py-3 px-4 font-medium text-sm">Username</th>
                  <th className="text-left py-3 px-4 font-medium text-sm">Email</th>
                  <th className="text-left py-3 px-4 font-medium text-sm">Role</th>
                  <th className="text-left py-3 px-4 font-medium text-sm">Status</th>
                  <th className="text-left py-3 px-4 font-medium text-sm">Joined</th>
                  <th className="text-left py-3 px-4 font-medium text-sm">Actions</th>
                </tr>
              </thead>
              <tbody>
                {data?.users?.map((u: AdminUserResponse) => (
                  <tr key={u.id} className="glass-table-row">
                    <td className="py-3 px-4 font-medium">{u.username}</td>
                    <td className="py-3 px-4 text-sm text-muted-foreground">{u.email}</td>
                    <td className="py-3 px-4">
                      <span className="glass-badge-purple capitalize">{u.role}</span>
                    </td>
                    <td className="py-3 px-4">
                      {u.is_active ? (
                        <CheckCircle size={16} weight="fill" className="text-green-500" />
                      ) : (
                        <XCircle size={16} weight="fill" className="text-red-500" />
                      )}
                    </td>
                    <td className="py-3 px-4 text-sm text-muted-foreground">
                      {u.created_at ? new Date(u.created_at).toLocaleDateString() : "—"}
                    </td>
                    <td className="py-3 px-4">
                      <button
                        onClick={() => setEditingUser(u)}
                        className="btn-outline text-xs px-2 py-1"
                      >
                        Edit
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="flex items-center justify-between">
            <p className="text-sm text-muted-foreground">
              Showing {data?.users?.length || 0} of {data?.total || 0} users
            </p>
            <div className="flex gap-2 justify-end">
              <button onClick={() => setPage(p => Math.max(1, p - 1))} disabled={page === 1} className="btn-outline text-sm px-3 py-1">Prev</button>
              <button onClick={() => setPage(p => p + 1)} disabled={page >= (data?.pages || 1)} className="btn-outline text-sm px-3 py-1">Next</button>
            </div>
          </div>
        </>
      )}

      {/* User Edit Modal */}
      {editingUser && (
        <div className="fixed inset-0 bg-black/60 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="glass-card rounded-2xl shadow-xl max-w-md w-full p-6">
            <h3 className="text-lg font-semibold mb-4">Edit User: {editingUser.username}</h3>
            <div className="space-y-4">
              <div>
                <label className="block text-sm font-medium mb-1.5">Role</label>
                <select
                  className="glass-input w-full"
                  value={editingUser.role || "user"}
                  onChange={(e) => setEditingUser({ ...editingUser, role: e.target.value })}
                >
                  <option value="user">User</option>
                  <option value="premium">Premium</option>
                  <option value="admin">Admin</option>
                </select>
              </div>
              <div>
                <label className="block text-sm font-medium mb-1.5">Account Status</label>
                <button
                  type="button"
                  onClick={() => setEditingUser({ ...editingUser, is_active: !editingUser.is_active })}
                  className={cn(
                    "relative inline-flex h-8 w-14 items-center rounded-full transition-colors",
                    editingUser.is_active ? "bg-green-500" : "bg-muted"
                  )}
                >
                  <span className={cn(
                    "inline-block h-6 w-6 transform rounded-full bg-background shadow-sm transition-transform",
                    editingUser.is_active ? "translate-x-7" : "translate-x-1"
                  )} />
                </button>
                <span className="ml-3 text-sm">{editingUser.is_active ? "Active" : "Disabled"}</span>
              </div>
              <div className="flex gap-3 pt-2">
                <button onClick={() => setEditingUser(null)} className="flex-1 btn-outline">Cancel</button>
                <button
                  onClick={() => updateUserMut.mutate({
                    id: editingUser.id,
                    data: { role: editingUser.role, is_active: editingUser.is_active },
                  })}
                  disabled={updateUserMut.isPending}
                  className="flex-1 btn-accent flex items-center justify-center gap-2"
                >
                  {updateUserMut.isPending && <CircleNotch size={14} className="animate-spin" />}
                  Save
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

/* ── AI Provider Config Selector ── */
function AIProviderConfigSelector() {
  const queryClient = useQueryClient();
  const { data: configData, isLoading } = useQuery({
    queryKey: ["admin-ai-provider-config"],
    queryFn: adminApi.aiProviderConfig,
  });
  const { data: modelsData } = useQuery({
    queryKey: ["admin-ai-available-models"],
    queryFn: adminApi.aiAvailableModels,
  });

  const appConfig = configData?.configs?.find((c) => c.scope === "app");
  const availableModels: AIAvailableModels = modelsData?.models ?? {};

  const [primary, setPrimary] = useState("gemini");
  const [fallback, setFallback] = useState("claude");
  const [fallbackEnabled, setFallbackEnabled] = useState(true);
  const [maxTokens, setMaxTokens] = useState(4000);
  const [temperature, setTemperature] = useState(0.7);
  const [geminiModel, setGeminiModel] = useState<string>("");
  const [claudeModel, setClaudeModel] = useState<string>("");
  const [grokModel, setGrokModel] = useState<string>("");
  const [dirty, setDirty] = useState(false);

  // Sync form state when config loads
  const [synced, setSynced] = useState(false);
  if (appConfig && !synced) {
    if (appConfig.primary_provider) setPrimary(appConfig.primary_provider);
    if (appConfig.fallback_provider) setFallback(appConfig.fallback_provider);
    if (appConfig.fallback_enabled !== undefined) setFallbackEnabled(appConfig.fallback_enabled);
    if (appConfig.max_tokens) setMaxTokens(appConfig.max_tokens);
    if (appConfig.temperature !== undefined) setTemperature(appConfig.temperature);
    setGeminiModel(appConfig.gemini_model ?? "");
    setClaudeModel(appConfig.claude_model ?? "");
    setGrokModel(appConfig.grok_model ?? "");
    setSynced(true);
  }

  const saveMut = useMutation({
    mutationFn: () =>
      adminApi.updateAiProviderConfig({
        primary_provider: primary,
        fallback_provider: fallback,
        fallback_enabled: fallbackEnabled,
        max_tokens: maxTokens,
        temperature,
        gemini_model: geminiModel || null,
        claude_model: claudeModel || null,
        grok_model: grokModel || null,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin-ai-provider-config"] });
      queryClient.invalidateQueries({ queryKey: ["admin-ai-providers"] });
      toast.success("AI provider configuration saved");
      setDirty(false);
    },
    onError: (err: ApiError) => {
      toast.error(err?.response?.data?.detail || "Failed to save configuration");
    },
  });

  const providers = [
    { value: "gemini", label: "Google Gemini" },
    { value: "claude", label: "Anthropic Claude" },
    { value: "grok", label: "xAI Grok" },
  ];

  if (isLoading) return null;

  return (
    <GlassCard className="p-6" hoverGlow={false}>
      <div className="flex items-center justify-between mb-4">
        <div>
          <h3 className="font-heading font-semibold">LLM Configuration</h3>
          <p className="text-xs text-muted-foreground mt-1">
            Select the primary and fallback AI providers for all platform analyses
          </p>
        </div>
        {appConfig?.updated_at && (
          <span className="text-xs text-muted-foreground">
            Last updated: {new Date(appConfig.updated_at).toLocaleString()}
          </span>
        )}
      </div>

      <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-4">
        {/* Primary Provider */}
        <div>
          <label className="block text-sm font-medium mb-1.5">Primary Provider</label>
          <select
            className="glass-input w-full"
            aria-label="Primary AI provider"
            value={primary}
            onChange={(e) => { setPrimary(e.target.value); setDirty(true); }}
          >
            {providers.map((p) => (
              <option key={p.value} value={p.value}>{p.label}</option>
            ))}
          </select>
          <p className="text-xs text-muted-foreground mt-1">Used for all AI requests first</p>
        </div>

        {/* Fallback Provider */}
        <div>
          <label className="block text-sm font-medium mb-1.5">Fallback Provider</label>
          <select
            className="glass-input w-full"
            aria-label="Fallback AI provider"
            value={fallback}
            onChange={(e) => { setFallback(e.target.value); setDirty(true); }}
          >
            {providers.filter((p) => p.value !== primary).map((p) => (
              <option key={p.value} value={p.value}>{p.label}</option>
            ))}
          </select>
          <p className="text-xs text-muted-foreground mt-1">Used when primary is unavailable</p>
        </div>

        {/* Fallback Toggle */}
        <div>
          <label className="block text-sm font-medium mb-1.5">Fallback Enabled</label>
          <button
            type="button"
            onClick={() => { setFallbackEnabled(!fallbackEnabled); setDirty(true); }}
            className={cn(
              "relative inline-flex h-8 w-14 items-center rounded-full transition-colors",
              fallbackEnabled ? "bg-green-500" : "bg-muted"
            )}
            aria-label="Toggle fallback"
          >
            <span className={cn(
              "inline-block h-6 w-6 transform rounded-full bg-background shadow-sm transition-transform",
              fallbackEnabled ? "translate-x-7" : "translate-x-1"
            )} />
          </button>
          <p className="text-xs text-muted-foreground mt-1">
            {fallbackEnabled ? "Auto-failover active" : "No failover — primary only"}
          </p>
        </div>
      </div>

      {/* Per-Provider Model Selection */}
      <div className="mt-4 pt-4 border-t">
        <h4 className="text-sm font-medium mb-3 flex items-center gap-2">
          <Gear size={16} />
          Model Selection
        </h4>
        <p className="text-xs text-muted-foreground mb-3">
          Override the default model for each provider. Leave as &ldquo;Default&rdquo; to use the
          platform default.
        </p>
        <div className="grid md:grid-cols-3 gap-4">
          {providers.map((p) => {
            const models = availableModels[p.value] ?? [];
            const value =
              p.value === "gemini" ? geminiModel :
              p.value === "claude" ? claudeModel : grokModel;
            const setter =
              p.value === "gemini" ? setGeminiModel :
              p.value === "claude" ? setClaudeModel : setGrokModel;
            return (
              <div key={p.value}>
                <label className="block text-sm font-medium mb-1.5">{p.label} Model</label>
                <select
                  className="glass-input w-full"
                  aria-label={`${p.label} model`}
                  data-testid={`model-select-${p.value}`}
                  value={value}
                  onChange={(e) => { setter(e.target.value); setDirty(true); }}
                >
                  <option value="">Default</option>
                  {models.map((m) => (
                    <option key={m.id} value={m.id}>{m.label}</option>
                  ))}
                </select>
              </div>
            );
          })}
        </div>
      </div>

      {/* Advanced Settings */}
      <div className="grid md:grid-cols-2 gap-4 mt-4 pt-4 border-t">
        <div>
          <label className="block text-sm font-medium mb-1.5">Max Tokens</label>
          <input
            type="number"
            className="glass-input w-full"
            aria-label="Max tokens"
            min={100}
            max={32000}
            step={100}
            value={maxTokens}
            onChange={(e) => { setMaxTokens(Number(e.target.value)); setDirty(true); }}
          />
        </div>
        <div>
          <label className="block text-sm font-medium mb-1.5">Temperature</label>
          <div className="flex items-center gap-3">
            <input
              type="range"
              className="flex-1"
              aria-label="Temperature"
              min={0}
              max={2}
              step={0.1}
              value={temperature}
              onChange={(e) => { setTemperature(Number(e.target.value)); setDirty(true); }}
            />
            <span className="text-sm font-mono w-10 text-right">{temperature.toFixed(1)}</span>
          </div>
        </div>
      </div>

      {/* Save Button */}
      <div className="flex items-center justify-end gap-3 mt-4 pt-4 border-t">
        {dirty && (
          <span className="text-xs text-amber-500 flex items-center gap-1">
            <Warning size={14} /> Unsaved changes
          </span>
        )}
        <button
          onClick={() => saveMut.mutate()}
          disabled={saveMut.isPending || !dirty}
          className="btn-accent text-sm px-6 flex items-center gap-2"
        >
          {saveMut.isPending && <CircleNotch size={14} className="animate-spin" />}
          Save Configuration
        </button>
      </div>
    </GlassCard>
  );
}

/* ── AI Providers Tab ── */
function AIProvidersTab() {
  const queryClient = useQueryClient();
  const { data, isLoading } = useQuery({
    queryKey: ["admin-ai-providers"],
    queryFn: adminApi.aiProviders,
    refetchInterval: 30_000,
  });
  const { data: healthData } = useQuery({
    queryKey: ["admin-ai-health"],
    queryFn: () => adminApi.aiHealthLogs(24),
  });
  const resetMut = useMutation({
    mutationFn: (provider: string) => adminApi.aiResetCircuit(provider),
    onSuccess: () => { queryClient.invalidateQueries({ queryKey: ["admin-ai-providers"] }); toast.success("Circuit reset"); },
  });

  if (isLoading) return <Loading />;

  const stateColor: Record<string, string> = {
    closed: "text-green-500",
    open: "text-red-500",
    half_open: "text-amber-500",
  };
  const stateLabel: Record<string, string> = {
    closed: "HEALTHY",
    open: "DOWN",
    half_open: "RECOVERING",
  };

  return (
    <div className="space-y-6">
      {/* LLM Configuration Selector */}
      <AIProviderConfigSelector />

      <GlassCard className="p-6" hoverGlow={false}>
        <div className="flex items-center justify-between mb-4">
          <h3 className="font-heading font-semibold">Provider Status</h3>
          <span className="text-xs text-muted-foreground">Priority: {data?.provider_priority?.join(" → ")}</span>
        </div>
        <div className="grid md:grid-cols-3 gap-4 stagger-in">
          {data?.providers && Object.entries(data.providers).map(([name, info]) => {
            const p = info as { state: string; model?: string; enabled?: boolean; failure_count?: number };
            return (
            <div key={name} className="glass-card rounded-xl p-4">
              <div className="flex items-center justify-between mb-2">
                <h4 className="font-semibold capitalize">{name}</h4>
                <span className={cn("text-xs font-medium uppercase", stateColor[p.state] || "")}>
                  {stateLabel[p.state] || p.state}
                </span>
              </div>
              <p className="text-xs text-muted-foreground mb-1">Model: {p.model}</p>
              <p className="text-xs text-muted-foreground mb-1">Enabled: {p.enabled ? "Yes" : "No"}</p>
              <p className="text-xs text-muted-foreground mb-3">Failures: {p.failure_count}</p>
              {p.state !== "closed" && (
                <button
                  onClick={() => resetMut.mutate(name)}
                  className="btn-outline text-xs px-3 py-1 flex items-center gap-1"
                >
                  <ArrowClockwise size={14} /> Reset Circuit
                </button>
              )}
            </div>
          );})}
        </div>
      </GlassCard>

      {/* Cache Stats */}
      {data?.cache_stats && (
        <GlassCard className="p-6" hoverGlow={false}>
          <SectionHeader title="LLM Cache" />
          <div className="grid grid-cols-3 md:grid-cols-4 gap-4">
            <div><p className="text-xs text-muted-foreground">Active Entries</p><p className="text-lg font-bold">{data.cache_stats.active_entries}</p></div>
            <div><p className="text-xs text-muted-foreground">Total Hits</p><p className="text-lg font-bold">{data.cache_stats.total_hits}</p></div>
            <div><p className="text-xs text-muted-foreground">Expired</p><p className="text-lg font-bold">{data.cache_stats.expired_entries}</p></div>
          </div>
        </GlassCard>
      )}

      {/* Health Summary */}
      {healthData?.summary && (
        <GlassCard className="p-6" hoverGlow={false}>
          <SectionHeader title="Health (24h)" />
          <div className="grid md:grid-cols-3 gap-4 stagger-in">
            {Object.entries(healthData.summary).map(([name, info]) => {
              const s = info as { total?: number; success_rate?: number; avg_latency_ms?: number };
              return (
              <div key={name} className="glass-card rounded-xl p-3">
                <h4 className="font-semibold capitalize mb-1">{name}</h4>
                <p className="text-xs">Total: {s.total} | Success: {s.success_rate}%</p>
                <p className="text-xs">Avg latency: {s.avg_latency_ms}ms</p>
              </div>
            );})}
          </div>
        </GlassCard>
      )}
    </div>
  );
}

/* ── Data Providers Tab ── */
function DataProvidersTab() {
  const queryClient = useQueryClient();
  const { data, isLoading } = useQuery({
    queryKey: ["admin-data-providers"],
    queryFn: adminApi.dataProviderStatus,
  });
  const resetMut = useMutation({
    mutationFn: (p: string) => adminApi.resetDataProviderCircuit(p),
    onSuccess: () => { queryClient.invalidateQueries({ queryKey: ["admin-data-providers"] }); toast.success("Circuit reset"); },
  });

  if (isLoading) return <Loading />;

  // Separate market data providers from macro providers
  const marketProviders = Object.entries(data?.providers ?? {}).filter(
    ([, info]) => !(info as { provider_type?: string }).provider_type
  );
  const macroProviders = Object.entries(data?.providers ?? {}).filter(
    ([, info]) => (info as { provider_type?: string }).provider_type === "macro"
  );

  return (
    <div className="space-y-6">
      <GlassCard className="p-6" hoverGlow={false}>
        <SectionHeader title="Market Data Providers" />
        <div className="grid md:grid-cols-2 gap-4 stagger-in">
          {marketProviders.map(([name, info]) => {
            const dp = info as { state: string; success_count: number; failure_count: number };
            return (
            <div key={name} className="glass-card rounded-xl p-4">
              <div className="flex items-center justify-between mb-2">
                <h4 className="font-semibold uppercase">{name}</h4>
                <span className={cn(
                  "text-xs font-medium uppercase",
                  dp.state === "closed" ? "text-green-500" : dp.state === "open" ? "text-red-500" : "text-amber-500"
                )}>
                  {dp.state === "closed" ? "HEALTHY" : dp.state === "open" ? "DOWN" : "RECOVERING"}
                </span>
              </div>
              <p className="text-xs text-muted-foreground mb-1">Successes: {dp.success_count}</p>
              <p className="text-xs text-muted-foreground mb-3">Failures: {dp.failure_count}</p>
              {dp.state !== "closed" && (
                <button onClick={() => resetMut.mutate(name)} className="btn-outline text-xs px-3 py-1">
                  <ArrowClockwise size={14} className="inline mr-1" /> Reset
                </button>
              )}
            </div>
          );})}
        </div>
      </GlassCard>

      {macroProviders.length > 0 && (
        <GlassCard className="p-6" hoverGlow={false}>
          <SectionHeader title="Macro Data Providers (FRED + DBnomics)" />
          <p className="text-xs text-muted-foreground mb-4">
            Economic data sources powering regime detection, dynamic WACC, and international macro dashboard.
          </p>
          <div className="grid md:grid-cols-2 gap-4 stagger-in">
            {macroProviders.map(([name, info]) => {
              const dp = info as {
                state: string; success_count: number; failure_count: number; detail?: string;
              };
              const displayName = name.replace("macro_", "").toUpperCase();
              return (
              <div key={name} className="glass-card rounded-xl p-4">
                <div className="flex items-center justify-between mb-2">
                  <h4 className="font-semibold">{displayName}</h4>
                  <span className={cn(
                    "text-xs font-medium uppercase",
                    dp.state === "closed" ? "text-green-500" : dp.state === "open" ? "text-red-500" : "text-amber-500"
                  )}>
                    {dp.state === "closed" ? "HEALTHY" : dp.state === "open" ? "DOWN" : "RECOVERING"}
                  </span>
                </div>
                {dp.detail && (
                  <p className="text-xs text-muted-foreground mb-1">Status: {dp.detail}</p>
                )}
                <p className="text-xs text-muted-foreground">
                  {name.includes("fred") ? "US economic data (rates, CPI, VIX, yields)" : "International data (ECB, BOE, Eurostat, IMF)"}
                </p>
              </div>
            );})}
          </div>
        </GlassCard>
      )}
    </div>
  );
}

/* ── Alerts Tab ── */
function AlertsTab() {
  const queryClient = useQueryClient();
  const { data, isLoading } = useQuery({ queryKey: ["admin-alerts"], queryFn: () => adminApi.listAlerts(false) });
  const [showCreate, setShowCreate] = useState(false);
  const [title, setTitle] = useState("");
  const [message, setMessage] = useState("");
  const [severity, setSeverity] = useState("info");

  const createMut = useMutation({
    mutationFn: () => adminApi.createAlert({ title, message, severity }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin-alerts"] });
      toast.success("Alert created");
      setShowCreate(false); setTitle(""); setMessage("");
    },
  });
  const dismissMut = useMutation({
    mutationFn: (id: number) => adminApi.dismissAlert(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["admin-alerts"] }),
  });

  return (
    <div className="space-y-4">
      <button onClick={() => setShowCreate(!showCreate)} className="btn-accent text-sm">
        {showCreate ? "Cancel" : "Create Alert"}
      </button>
      {showCreate && (
        <GlassCard className="p-4 space-y-3" hoverGlow={false}>
          <input className="glass-input w-full" placeholder="Title" aria-label="Alert title" value={title} onChange={(e) => setTitle(e.target.value)} />
          <textarea className="glass-input w-full" placeholder="Message" aria-label="Alert message" rows={3} value={message} onChange={(e) => setMessage(e.target.value)} />
          <select className="glass-input" aria-label="Alert severity" value={severity} onChange={(e) => setSeverity(e.target.value)}>
            <option value="info">Info</option><option value="warning">Warning</option><option value="error">Error</option><option value="critical">Critical</option>
          </select>
          <button onClick={() => createMut.mutate()} className="btn-accent text-sm" disabled={!title || !message}>Send Alert</button>
        </GlassCard>
      )}
      {isLoading ? <Loading /> : (
        <div className="space-y-2">
          {data?.alerts?.map((a: AdminAlert) => (
            <GlassCard key={a.id} className={cn("p-4 flex items-start justify-between", !a.is_active && "opacity-50")} hoverGlow={false}>
              <div>
                <div className="flex items-center gap-2 mb-1">
                  <span className={cn(
                    a.severity === "critical" ? "glass-badge-red" :
                    a.severity === "error" ? "glass-badge-red" :
                    a.severity === "warning" ? "glass-badge-amber" :
                    "glass-badge-purple",
                    "uppercase"
                  )}>{a.severity}</span>
                  <h4 className="font-semibold">{a.title}</h4>
                </div>
                <p className="text-sm text-muted-foreground">{a.message}</p>
                <p className="text-xs text-muted-foreground mt-1">By {a.created_by} · {a.created_at ? new Date(a.created_at).toLocaleString() : ""}</p>
              </div>
              {a.is_active && (
                <button onClick={() => dismissMut.mutate(a.id)} className="btn-outline text-xs px-2 py-1">Dismiss</button>
              )}
            </GlassCard>
          ))}
          {!data?.alerts?.length && <p className="text-muted-foreground text-center py-8">No alerts</p>}
        </div>
      )}
    </div>
  );
}

/* ── Feature Flags Tab ── */
function FeatureFlagsTab() {
  const queryClient = useQueryClient();
  const { data, isLoading } = useQuery({ queryKey: ["admin-flags"], queryFn: adminApi.featureFlags });
  const toggleMut = useMutation({
    mutationFn: ({ key, value }: { key: string; value: string }) => adminApi.setFeatureFlag(key, value),
    onSuccess: () => { queryClient.invalidateQueries({ queryKey: ["admin-flags"] }); toast.success("Flag updated"); },
    onError: () => toast.error("Failed to update flag"),
  });
  const [newKey, setNewKey] = useState("");
  const [newVal, setNewVal] = useState("true");

  if (isLoading) return <Loading />;

  return (
    <div className="space-y-4">
      {/* Create new flag */}
      <GlassCard className="p-4 flex items-end gap-3" hoverGlow={false}>
        <div className="flex-1">
          <label className="block text-xs font-medium mb-1">Flag Key</label>
          <input className="glass-input w-full" placeholder="e.g. enable_crypto" value={newKey} onChange={(e) => setNewKey(e.target.value)} />
        </div>
        <div className="w-32">
          <label className="block text-xs font-medium mb-1">Value</label>
          <select className="glass-input w-full" value={newVal} onChange={(e) => setNewVal(e.target.value)}>
            <option value="true">true</option>
            <option value="false">false</option>
          </select>
        </div>
        <button
          onClick={() => { if (newKey) { toggleMut.mutate({ key: newKey, value: newVal }); setNewKey(""); } }}
          className="btn-accent text-sm px-4"
          disabled={!newKey}
        >
          Add Flag
        </button>
      </GlassCard>

      <GlassCard className="p-6" hoverGlow={false}>
        <SectionHeader title="Feature Flags" />
        {data?.flags?.length ? (
          <div className="space-y-2">
            {data.flags.map((f: FeatureFlag) => (
              <div key={f.id} className="flex items-center justify-between p-3 glass-card rounded-xl">
                <div>
                  <p className="font-medium text-sm">{f.key}</p>
                  {f.description && <p className="text-xs text-muted-foreground">{f.description}</p>}
                </div>
                <button
                  onClick={() => toggleMut.mutate({ key: f.key, value: f.value === "true" ? "false" : "true" })}
                  disabled={toggleMut.isPending}
                  className={cn(
                    "relative inline-flex h-7 w-12 items-center rounded-full transition-colors",
                    f.value === "true" ? "bg-green-500" : "bg-muted"
                  )}
                >
                  <span className={cn(
                    "inline-block h-5 w-5 transform rounded-full bg-background shadow-sm transition-transform",
                    f.value === "true" ? "translate-x-6" : "translate-x-1"
                  )} />
                </button>
              </div>
            ))}
          </div>
        ) : (
          <p className="text-muted-foreground text-center py-8">No feature flags configured yet.</p>
        )}
      </GlassCard>
    </div>
  );
}

/* ── Banners Tab ── */
function BannersTab() {
  const queryClient = useQueryClient();
  const { data, isLoading } = useQuery({ queryKey: ["admin-banners"], queryFn: () => adminApi.listBanners(false) });
  const [msg, setMsg] = useState("");
  const [type, setType] = useState("info");
  const createMut = useMutation({
    mutationFn: () => adminApi.createBanner({ message: msg, banner_type: type }),
    onSuccess: () => { queryClient.invalidateQueries({ queryKey: ["admin-banners"] }); toast.success("Banner created"); setMsg(""); },
  });
  const toggleMut = useMutation({
    mutationFn: (id: number) => adminApi.toggleBanner(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["admin-banners"] }),
  });

  return (
    <div className="space-y-4">
      <GlassCard className="p-4 flex items-center gap-3" hoverGlow={false}>
        <input className="glass-input flex-1" placeholder="Banner message..." aria-label="Banner message" value={msg} onChange={(e) => setMsg(e.target.value)} />
        <select className="glass-input w-32" aria-label="Banner type" value={type} onChange={(e) => setType(e.target.value)}>
          <option value="info">Info</option><option value="warning">Warning</option><option value="success">Success</option><option value="maintenance">Maintenance</option>
        </select>
        <button onClick={() => createMut.mutate()} className="btn-accent text-sm" disabled={!msg}>Create</button>
      </GlassCard>
      {isLoading ? <Loading /> : (
        <div className="space-y-2">
          {data?.banners?.map((b: Banner) => (
            <GlassCard key={b.id} className={cn("p-4 flex items-center justify-between", !b.is_active && "opacity-50")} hoverGlow={false}>
              <div>
                <span className="glass-badge-muted mr-2 uppercase">{b.banner_type}</span>
                <span className="text-sm">{b.message}</span>
              </div>
              <button onClick={() => toggleMut.mutate(b.id)} className="btn-outline text-xs px-2 py-1">
                {b.is_active ? "Deactivate" : "Activate"}
              </button>
            </GlassCard>
          ))}
        </div>
      )}
    </div>
  );
}

/* ── Audit Tab ── */
function AuditTab() {
  const [page, setPage] = useState(1);
  const { data, isLoading } = useQuery({
    queryKey: ["admin-audit", page],
    queryFn: () => adminApi.auditLogs(page),
  });

  if (isLoading) return <Loading />;

  return (
    <div className="space-y-4">
      <div className="overflow-x-auto">
        <table className="w-full">
          <thead>
            <tr className="border-b border-border/50 bg-muted/30 backdrop-blur-sm">
              <th className="text-left py-3 px-4 font-medium text-sm">Type</th>
              <th className="text-left py-3 px-4 font-medium text-sm">Category</th>
              <th className="text-left py-3 px-4 font-medium text-sm">Severity</th>
              <th className="text-left py-3 px-4 font-medium text-sm">Actor</th>
              <th className="text-left py-3 px-4 font-medium text-sm">Resource</th>
              <th className="text-left py-3 px-4 font-medium text-sm">Time</th>
            </tr>
          </thead>
          <tbody>
            {data?.logs?.map((log: AuditLog) => (
              <tr key={log.id} className="glass-table-row">
                <td className="py-3 px-4 text-sm">{log.event_type}</td>
                <td className="py-3 px-4 text-sm">{log.category}</td>
                <td className="py-3 px-4">
                  <span className={cn(
                    log.severity === "critical" ? "glass-badge-red" :
                    log.severity === "warning" ? "glass-badge-amber" : "glass-badge-purple"
                  )}>{log.severity}</span>
                </td>
                <td className="py-3 px-4 text-sm text-muted-foreground">{log.actor_id}</td>
                <td className="py-3 px-4 text-sm text-muted-foreground">{log.resource_type} {log.resource_id}</td>
                <td className="py-3 px-4 text-xs text-muted-foreground">{log.created_at ? new Date(log.created_at).toLocaleString() : "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!data?.logs?.length && <p className="text-muted-foreground text-center py-8">No audit logs</p>}
      <div className="flex gap-2 justify-end">
        <button onClick={() => setPage(p => Math.max(1, p - 1))} disabled={page === 1} className="btn-outline text-sm px-3 py-1">Prev</button>
        <button onClick={() => setPage(p => p + 1)} disabled={page >= (data?.pages || 1)} className="btn-outline text-sm px-3 py-1">Next</button>
      </div>
    </div>
  );
}

/* ── Billing Tab ── */
/* ── Costs Tab ── */
function CostsTab() {
  const [days, setDays] = useState(30);
  const { data: summary, isLoading: summaryLoading } = useQuery({
    queryKey: ["admin-cost-summary", days],
    queryFn: () => adminApi.costSummary(days),
  });
  const { data: dailyData } = useQuery({
    queryKey: ["admin-cost-daily", days],
    queryFn: () => adminApi.costDaily(days),
  });
  const { data: byProvider } = useQuery({
    queryKey: ["admin-cost-by-provider", days],
    queryFn: () => adminApi.costByProvider(days),
  });
  const { data: vsRevenue } = useQuery({
    queryKey: ["admin-cost-vs-revenue", days],
    queryFn: () => adminApi.costVsRevenue(days),
  });

  if (summaryLoading) return <Loading />;

  const totals = summary?.totals;

  return (
    <div className="space-y-6">
      {/* Date Range Selector */}
      <div className="flex items-center gap-2">
        <span className="text-sm text-muted-foreground">Period:</span>
        {[7, 30, 90].map((d) => (
          <button
            key={d}
            onClick={() => setDays(d)}
            className={cn(
              "px-3 py-1 text-sm rounded-lg transition-colors",
              days === d ? "bg-primary text-primary-foreground" : "bg-muted/50 hover:bg-muted"
            )}
          >
            {d}d
          </button>
        ))}
      </div>

      {/* Summary Cards */}
      <div className="grid grid-cols-2 md:grid-cols-5 gap-4 stagger-in">
        <StatCard label="Total Spend" value={`$${n(totals?.cost_usd).toFixed(2)}`} icon={CurrencyDollar} color="text-red-500" />
        <StatCard label="AI Costs" value={`$${n(totals?.ai_cost_usd).toFixed(2)}`} icon={Brain} color="text-purple-500" />
        <StatCard label="Data Costs" value={`$${n(totals?.data_cost_usd).toFixed(2)}`} icon={Database} color="text-blue-500" />
        <StatCard label="Broker Costs" value={`$${n(totals?.broker_cost_usd).toFixed(2)}`} icon={ChartBar} color="text-amber-500" />
        <StatCard
          label="Net Margin"
          value={vsRevenue?.margin ? `${n(vsRevenue.margin.margin_pct)}%` : "N/A"}
          icon={CreditCard}
          color={vsRevenue?.margin && n(vsRevenue.margin.net_usd) >= 0 ? "text-green-500" : "text-red-500"}
        />
      </div>

      {/* Cost vs Revenue */}
      {vsRevenue?.costs && vsRevenue.revenue && vsRevenue.margin && (
        <GlassCard className="p-6" hoverGlow={false}>
          <SectionHeader title={`Cost vs Revenue (${days}d)`} />
          <div className="grid grid-cols-3 gap-4">
            <div className="p-4 bg-red-500/10 rounded-xl">
              <p className="text-xs text-muted-foreground">Total Costs</p>
              <p className="text-2xl font-bold text-red-500">${n(vsRevenue.costs.total_usd).toFixed(2)}</p>
            </div>
            <div className="p-4 bg-green-500/10 rounded-xl">
              <p className="text-xs text-muted-foreground">Revenue</p>
              <p className="text-2xl font-bold text-green-500">${n(vsRevenue.revenue.total_usd).toFixed(2)}</p>
              {n(vsRevenue.revenue.mrr_usd) > 0 && (
                <p className="text-xs text-muted-foreground mt-1">MRR: ${n(vsRevenue.revenue.mrr_usd).toFixed(2)}</p>
              )}
            </div>
            <div className={cn("p-4 rounded-xl", n(vsRevenue.margin.net_usd) >= 0 ? "bg-green-500/10" : "bg-red-500/10")}>
              <p className="text-xs text-muted-foreground">Net Margin</p>
              <p className={cn("text-2xl font-bold", n(vsRevenue.margin.net_usd) >= 0 ? "text-green-500" : "text-red-500")}>
                ${n(vsRevenue.margin.net_usd).toFixed(2)}
              </p>
              <p className="text-xs text-muted-foreground mt-1">{n(vsRevenue.margin.margin_pct)}%</p>
            </div>
          </div>
        </GlassCard>
      )}

      {/* Daily Cost Breakdown */}
      {dailyData?.daily && dailyData.daily.length > 0 && (
        <GlassCard className="p-6" hoverGlow={false}>
          <SectionHeader title="Daily Cost Trend" />
          <div className="space-y-2 max-h-96 overflow-y-auto">
            {dailyData.daily.map((entry) => (
              <div key={entry.date} className="flex items-center justify-between p-3 glass-card rounded-xl">
                <span className="text-sm font-medium">{entry.date}</span>
                <div className="flex items-center gap-4">
                  {Object.entries(entry.providers ?? {}).map(([prov, data]) => (
                    <span key={prov} className="text-xs text-muted-foreground">
                      {prov}: ${n(data.cost_usd).toFixed(4)} ({n(data.calls)} calls)
                    </span>
                  ))}
                  <span className="text-sm font-bold">${n(entry.total_cost).toFixed(4)}</span>
                </div>
              </div>
            ))}
          </div>
        </GlassCard>
      )}

      {/* Provider Breakdown */}
      {byProvider?.providers && Object.keys(byProvider.providers).length > 0 && (
        <GlassCard className="p-6" hoverGlow={false}>
          <SectionHeader title="Provider Breakdown" />
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b">
                  <th className="text-left py-2 font-medium">Provider</th>
                  <th className="text-left py-2 font-medium">Model / Endpoint</th>
                  <th className="text-right py-2 font-medium">Calls</th>
                  <th className="text-right py-2 font-medium">Tokens In</th>
                  <th className="text-right py-2 font-medium">Tokens Out</th>
                  <th className="text-right py-2 font-medium">Cost</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(byProvider.providers).map(([prov, info]) => (
                  <Fragment key={prov}>
                    <tr className="border-b bg-muted/20 font-semibold">
                      <td className="py-2 capitalize">{prov}</td>
                      <td className="py-2 text-muted-foreground">All</td>
                      <td className="py-2 text-right">{n(info.total_calls).toLocaleString()}</td>
                      <td className="py-2 text-right">—</td>
                      <td className="py-2 text-right">—</td>
                      <td className="py-2 text-right">${n(info.total_cost_usd).toFixed(4)}</td>
                    </tr>
                    {(info.call_types ?? []).map((ct) => (
                      <tr key={`${prov}-${ct.call_type}`} className="border-b">
                        <td className="py-2"></td>
                        <td className="py-2 text-muted-foreground text-xs">{ct.call_type}</td>
                        <td className="py-2 text-right">{n(ct.calls).toLocaleString()}</td>
                        <td className="py-2 text-right">{ct.tokens_in ? n(ct.tokens_in).toLocaleString() : "—"}</td>
                        <td className="py-2 text-right">{ct.tokens_out ? n(ct.tokens_out).toLocaleString() : "—"}</td>
                        <td className="py-2 text-right">${n(ct.cost_usd).toFixed(4)}</td>
                      </tr>
                    ))}
                  </Fragment>
                ))}
              </tbody>
            </table>
          </div>
        </GlassCard>
      )}

      {/* Empty state */}
      {(!summary?.by_provider || Object.keys(summary.by_provider).length === 0) && (
        <GlassCard className="p-12 text-center" hoverGlow={false}>
          <CurrencyDollar size={48} weight="light" className="text-muted-foreground mx-auto mb-4" />
          <h3 className="font-heading font-semibold text-lg mb-2">No Cost Data Yet</h3>
          <p className="text-muted-foreground text-sm">
            Cost tracking will populate automatically as AI and data provider API calls are made.
          </p>
        </GlassCard>
      )}
    </div>
  );
}

function BillingTab() {
  const queryClient = useQueryClient();
  const { data: revenueData, isLoading } = useQuery({
    queryKey: ["admin-revenue"],
    queryFn: () => adminApi.revenue(30),
  });
  const [grantUserId, setGrantUserId] = useState("");
  const [grantAmount, setGrantAmount] = useState(10);
  const [grantReason, setGrantReason] = useState("");
  const grantMut = useMutation({
    mutationFn: () => adminApi.grantCredits(grantUserId, grantAmount, grantReason),
    onSuccess: () => {
      toast.success(`${grantAmount} credits granted`);
      setGrantUserId(""); setGrantAmount(10); setGrantReason("");
      queryClient.invalidateQueries({ queryKey: ["admin-revenue"] });
    },
    onError: () => toast.error("Failed to grant credits"),
  });

  if (isLoading) return <Loading />;

  return (
    <div className="space-y-6">
      {/* Revenue Overview */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4 stagger-in">
        <StatCard label="Total Revenue" value={`$${n(revenueData?.total_revenue).toLocaleString()}`} icon={CreditCard} color="text-green-500" />
        <StatCard label="Active Subs" value={n(revenueData?.active_subscriptions)} icon={Users} color="text-blue-500" />
        <StatCard label="Credits Sold" value={n(revenueData?.credits_sold)} icon={Lightning} color="text-amber-500" />
        <StatCard label="MRR" value={`$${n(revenueData?.mrr).toLocaleString()}`} icon={ChartBar} />
      </div>

      {/* Revenue Breakdown */}
      {revenueData?.breakdown && (
        <GlassCard className="p-6" hoverGlow={false}>
          <SectionHeader title="Revenue Breakdown (30d)" />
          <div className="space-y-3">
            {Object.entries(revenueData.breakdown).map(([key, val]) => (
              <div key={key} className="flex items-center justify-between p-3 glass-card rounded-xl">
                <span className="text-sm font-medium capitalize">{key.replace(/_/g, " ")}</span>
                <span className="text-sm font-bold">${n(val).toLocaleString()}</span>
              </div>
            ))}
          </div>
        </GlassCard>
      )}

      {/* Grant Credits */}
      <GlassCard className="p-6" hoverGlow={false}>
        <SectionHeader title="Grant Credits" />
        <div className="grid md:grid-cols-4 gap-3 items-end">
          <div>
            <label className="block text-xs font-medium mb-1">User ID</label>
            <input className="glass-input w-full" placeholder="User ID or email" value={grantUserId} onChange={(e) => setGrantUserId(e.target.value)} />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Credits</label>
            <input type="number" className="glass-input w-full" min={1} max={10000} value={grantAmount} onChange={(e) => setGrantAmount(Number(e.target.value))} />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Reason</label>
            <input className="glass-input w-full" placeholder="e.g. Promotional" value={grantReason} onChange={(e) => setGrantReason(e.target.value)} />
          </div>
          <button
            onClick={() => grantMut.mutate()}
            disabled={!grantUserId || !grantReason || grantMut.isPending}
            className="btn-accent text-sm flex items-center justify-center gap-2"
          >
            {grantMut.isPending && <CircleNotch size={14} className="animate-spin" />}
            Grant Credits
          </button>
        </div>
      </GlassCard>
    </div>
  );
}

/* ── SDLC Agents Tab ── */
function SDLCTab() {
  const [view, setView] = useState<"agents" | "runs" | "processing" | "run-detail" | "agent-history" | "audit-reports">("agents");
  const [selectedRunId, setSelectedRunId] = useState<string>("");
  const [selectedAgent, setSelectedAgent] = useState<string>("");

  return (
    <div className="space-y-4">
      {/* Sub-navigation */}
      <div className="flex gap-2 mb-4">
        {([
          { id: "agents" as const, label: "All Agents", icon: Robot },
          { id: "runs" as const, label: "Pipeline Runs", icon: Scroll },
          { id: "processing" as const, label: "Live Processing", icon: Eye },
          { id: "audit-reports" as const, label: "Audit Reports", icon: MagnifyingGlass },
        ]).map((item) => {
          const Icon = item.icon;
          return (
            <button
              key={item.id}
              onClick={() => setView(item.id)}
              className={cn(
                "flex items-center gap-2 px-3 py-1.5 rounded-lg text-sm font-medium transition-colors",
                view === item.id ? "bg-amber-500/20 text-amber-500" : "bg-muted/50 hover:bg-muted"
              )}
            >
              <Icon size={14} />
              {item.label}
            </button>
          );
        })}
        {view === "run-detail" && (
          <button onClick={() => setView("runs")} className="flex items-center gap-1 px-3 py-1.5 rounded-lg text-sm bg-muted/50 hover:bg-muted">
            <ArrowLeft size={14} /> Back to Runs
          </button>
        )}
        {view === "agent-history" && (
          <button onClick={() => setView("agents")} className="flex items-center gap-1 px-3 py-1.5 rounded-lg text-sm bg-muted/50 hover:bg-muted">
            <ArrowLeft size={14} /> Back to Agents
          </button>
        )}
      </div>

      {view === "agents" && (
        <SDLCAgentsView
          onViewHistory={(name) => { setSelectedAgent(name); setView("agent-history"); }}
        />
      )}
      {view === "runs" && (
        <SDLCRunsView onViewDetail={(runId) => { setSelectedRunId(runId); setView("run-detail"); }} />
      )}
      {view === "processing" && <SDLCProcessingView />}
      {view === "run-detail" && selectedRunId && <SDLCRunDetailView runId={selectedRunId} />}
      {view === "agent-history" && selectedAgent && <SDLCAgentHistoryView agentName={selectedAgent} />}
      {view === "audit-reports" && <AuditDashboard />}
    </div>
  );
}

/* ── SDLC: All Agents View ── */
function SDLCAgentsView({ onViewHistory }: { onViewHistory: (name: string) => void }) {
  const queryClient = useQueryClient();
  const { data, isLoading } = useQuery({
    queryKey: ["admin-sdlc-agents"],
    queryFn: adminApi.sdlcAgents,
  });
  const [editingAgent, setEditingAgent] = useState<string | null>(null);
  const [editBudget, setEditBudget] = useState<number>(120000);

  const updateBudgetMut = useMutation({
    mutationFn: ({ name, budget }: { name: string; budget: number | null }) =>
      adminApi.sdlcUpdateTokenBudget(name, budget),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin-sdlc-agents"] });
      toast.success("Token budget updated");
      setEditingAgent(null);
    },
    onError: () => toast.error("Failed to update token budget"),
  });

  if (isLoading) return <Loading />;

  const defaultBudget = data?.default_token_budget || 120000;

  const agentCategories: Record<string, string[]> = {
    "Sequential (Coding)": ["requirements_agent", "design_agent", "implementation_agent"],
    "Specialized Implementation": ["backend_agent", "frontend_agent", "data_agent", "finance_agent"],
    "Parallel Verification": ["test_agent", "e2e_agent", "security_agent", "compliance_agent"],
    "Review & Documentation": ["review_agent", "documentation_agent"],
    "Deploy & Monitor": ["deployment_agent", "monitoring_agent"],
  };

  return (
    <div className="space-y-6">
      {/* Default Budget Info */}
      <GlassCard className="p-4 flex items-center justify-between" hoverGlow={false}>
        <div>
          <h3 className="font-heading font-semibold">Global Default Token Budget</h3>
          <p className="text-sm text-muted-foreground">
            Agents without a custom budget use this limit: <span className="font-mono font-bold">{defaultBudget.toLocaleString()}</span> tokens
          </p>
        </div>
        <div className="text-sm text-muted-foreground">
          {data?.agents?.length || 0} agents registered
        </div>
      </GlassCard>

      {/* Agents by Category */}
      {Object.entries(agentCategories).map(([category, agentNames]) => {
        const agents = agentNames
          .map((n) => data?.agents?.find((a: SDLCAgentSummary) => a.agent_name === n))
          .filter(Boolean) as SDLCAgentSummary[];

        if (!agents.length) return null;

        return (
          <GlassCard key={category} className="p-6" hoverGlow={false}>
            <SectionHeader title={category} />
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-border/50 bg-muted/30 backdrop-blur-sm">
                    <th className="text-left py-2 px-3 font-medium">Agent</th>
                    <th className="text-right py-2 px-3 font-medium">Token Budget</th>
                    <th className="text-right py-2 px-3 font-medium">Runs</th>
                    <th className="text-right py-2 px-3 font-medium">Success</th>
                    <th className="text-right py-2 px-3 font-medium">Avg Quality</th>
                    <th className="text-right py-2 px-3 font-medium">Total Cost</th>
                    <th className="text-right py-2 px-3 font-medium">Last Run</th>
                    <th className="text-right py-2 px-3 font-medium">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {agents.map((agent) => {
                    const successRate = agent.total_runs > 0
                      ? ((agent.successful_runs / agent.total_runs) * 100).toFixed(0)
                      : "—";

                    return (
                      <tr key={agent.agent_name} className="glass-table-row">
                        <td className="py-2.5 px-3">
                          <div className="font-medium">{agent.agent_name.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase()).replace(" Agent", "")}</div>
                          <div className="text-xs text-muted-foreground font-mono">{agent.agent_name}</div>
                        </td>
                        <td className="py-2.5 px-3 text-right">
                          {editingAgent === agent.agent_name ? (
                            <div className="flex items-center gap-2 justify-end">
                              <input
                                type="number"
                                className="glass-input w-28 text-sm text-right"
                                min={10000}
                                max={200000}
                                step={5000}
                                value={editBudget}
                                onChange={(e) => setEditBudget(Number(e.target.value))}
                              />
                              <button
                                onClick={() => updateBudgetMut.mutate({ name: agent.agent_name, budget: editBudget })}
                                disabled={updateBudgetMut.isPending}
                                className="btn-accent text-xs px-2 py-1"
                              >
                                {updateBudgetMut.isPending ? <CircleNotch size={12} className="animate-spin" /> : "Save"}
                              </button>
                              <button onClick={() => setEditingAgent(null)} className="btn-outline text-xs px-2 py-1">
                                Cancel
                              </button>
                            </div>
                          ) : (
                            <span className={cn("font-mono", agent.has_custom_budget && "text-amber-500 font-bold")}>
                              {agent.token_budget.toLocaleString()}
                              {agent.has_custom_budget && " *"}
                            </span>
                          )}
                        </td>
                        <td className="py-2.5 px-3 text-right font-mono">{agent.total_runs}</td>
                        <td className="py-2.5 px-3 text-right">
                          <span className={cn(
                            "font-mono",
                            Number(successRate) >= 90 ? "text-green-500" :
                            Number(successRate) >= 70 ? "text-amber-500" :
                            successRate !== "—" ? "text-red-500" : ""
                          )}>
                            {successRate}{successRate !== "—" ? "%" : ""}
                          </span>
                        </td>
                        <td className="py-2.5 px-3 text-right">
                          {agent.avg_quality_score !== null ? (
                            <span className={cn(
                              "font-mono font-bold",
                              agent.avg_quality_score >= 8 ? "text-green-500" :
                              agent.avg_quality_score >= 6 ? "text-amber-500" : "text-red-500"
                            )}>
                              {agent.avg_quality_score}/10
                            </span>
                          ) : "—"}
                        </td>
                        <td className="py-2.5 px-3 text-right font-mono">${agent.total_cost_usd.toFixed(2)}</td>
                        <td className="py-2.5 px-3 text-right text-xs text-muted-foreground">
                          {agent.last_run_at ? new Date(agent.last_run_at).toLocaleDateString() : "Never"}
                        </td>
                        <td className="py-2.5 px-3 text-right">
                          <div className="flex gap-1 justify-end">
                            <button
                              onClick={() => { setEditingAgent(agent.agent_name); setEditBudget(agent.token_budget); }}
                              className="btn-outline text-xs px-2 py-1 flex items-center gap-1"
                              title="Edit token budget"
                            >
                              <Gear size={12} /> Budget
                            </button>
                            {agent.has_custom_budget && (
                              <button
                                onClick={() => updateBudgetMut.mutate({ name: agent.agent_name, budget: null })}
                                className="btn-outline text-xs px-2 py-1"
                                title="Reset to default"
                              >
                                Reset
                              </button>
                            )}
                            <button
                              onClick={() => onViewHistory(agent.agent_name)}
                              className="btn-outline text-xs px-2 py-1 flex items-center gap-1"
                              title="View run history"
                            >
                              <Eye size={12} /> History
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </GlassCard>
        );
      })}
    </div>
  );
}

/* ── SDLC: Pipeline Runs View ── */
function SDLCRunsView({ onViewDetail }: { onViewDetail: (runId: string) => void }) {
  const [page, setPage] = useState(1);
  const { data, isLoading } = useQuery({
    queryKey: ["admin-sdlc-runs", page],
    queryFn: () => adminApi.sdlcRuns(page),
  });

  if (isLoading) return <Loading />;

  const decisionColor: Record<string, string> = {
    approved: "glass-badge-green",
    hold: "glass-badge-amber",
    aborted: "glass-badge-red",
    rolled_back: "glass-badge-red",
    dry_run: "glass-badge-purple",
  };

  return (
    <div className="space-y-4">
      <GlassCard className="p-6" hoverGlow={false}>
        <SectionHeader title={`Pipeline Runs (${data?.total || 0} total)`} />
        {data?.runs?.length ? (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-border/50 bg-muted/30 backdrop-blur-sm">
                    <th className="text-left py-2 px-3 font-medium">Task</th>
                    <th className="text-left py-2 px-3 font-medium">Trigger</th>
                    <th className="text-left py-2 px-3 font-medium">Decision</th>
                    <th className="text-right py-2 px-3 font-medium">Tokens</th>
                    <th className="text-right py-2 px-3 font-medium">Cost</th>
                    <th className="text-left py-2 px-3 font-medium">Started</th>
                    <th className="text-right py-2 px-3 font-medium">Details</th>
                  </tr>
                </thead>
                <tbody>
                  {data.runs.map((run: SDLCTaskRunSummary) => (
                    <tr key={run.run_id} className="glass-table-row">
                      <td className="py-2.5 px-3 max-w-xs">
                        <div className="truncate font-medium">{run.task_description || "—"}</div>
                        {run.error_message && (
                          <div className="text-xs text-red-500 truncate">{run.error_message}</div>
                        )}
                      </td>
                      <td className="py-2.5 px-3">
                        <span className="glass-badge-muted uppercase">{run.trigger_source || "—"}</span>
                      </td>
                      <td className="py-2.5 px-3">
                        {run.deploy_decision ? (
                          <span className={cn("uppercase", decisionColor[run.deploy_decision] || "glass-badge-muted")}>
                            {run.deploy_decision}
                          </span>
                        ) : (
                          <span className="text-xs text-muted-foreground">pending</span>
                        )}
                      </td>
                      <td className="py-2.5 px-3 text-right font-mono text-xs">
                        {run.total_tokens_used ? run.total_tokens_used.toLocaleString() : "—"}
                      </td>
                      <td className="py-2.5 px-3 text-right font-mono text-xs">${run.total_cost_usd.toFixed(2)}</td>
                      <td className="py-2.5 px-3 text-xs text-muted-foreground">
                        {run.started_at ? new Date(run.started_at).toLocaleString() : "—"}
                      </td>
                      <td className="py-2.5 px-3 text-right">
                        <button
                          onClick={() => onViewDetail(run.run_id)}
                          className="btn-outline text-xs px-2 py-1 flex items-center gap-1 ml-auto"
                        >
                          View <CaretRight size={12} />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="flex gap-2 justify-end mt-4">
              <button onClick={() => setPage((p) => Math.max(1, p - 1))} disabled={page === 1} className="btn-outline text-sm px-3 py-1">Prev</button>
              <span className="text-sm text-muted-foreground py-1">Page {page} / {data?.pages || 1}</span>
              <button onClick={() => setPage((p) => p + 1)} disabled={page >= (data?.pages || 1)} className="btn-outline text-sm px-3 py-1">Next</button>
            </div>
          </>
        ) : (
          <p className="text-muted-foreground text-center py-8">No SDLC pipeline runs yet.</p>
        )}
      </GlassCard>
    </div>
  );
}

/* ── SDLC: Run Detail View ── */
function SDLCRunDetailView({ runId }: { runId: string }) {
  const { data, isLoading } = useQuery({
    queryKey: ["admin-sdlc-run-detail", runId],
    queryFn: () => adminApi.sdlcRunDetail(runId),
  });

  if (isLoading) return <Loading />;
  if (!data) return <p className="text-muted-foreground text-center py-8">Run not found.</p>;

  return (
    <div className="space-y-6">
      {/* Run Summary */}
      <GlassCard className="p-6" hoverGlow={false}>
        <SectionHeader title={`Pipeline Run: ${data.run_id}`} />
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-4">
          <div>
            <p className="text-xs text-muted-foreground">Trigger</p>
            <p className="text-sm font-medium uppercase">{data.trigger_source || "—"}</p>
          </div>
          <div>
            <p className="text-xs text-muted-foreground">Decision</p>
            <p className="text-sm font-bold uppercase">{data.deploy_decision || "pending"}</p>
          </div>
          <div>
            <p className="text-xs text-muted-foreground">Total Cost</p>
            <p className="text-sm font-mono">${data.total_cost_usd.toFixed(4)}</p>
          </div>
          <div>
            <p className="text-xs text-muted-foreground">Duration</p>
            <p className="text-sm">
              {data.started_at && data.completed_at
                ? `${((new Date(data.completed_at).getTime() - new Date(data.started_at).getTime()) / 1000).toFixed(0)}s`
                : data.started_at ? "In progress" : "—"}
            </p>
          </div>
        </div>
        {data.task_description && (
          <div className="p-3 glass-card rounded-xl">
            <p className="text-xs text-muted-foreground mb-1">Task Description</p>
            <p className="text-sm">{data.task_description}</p>
          </div>
        )}
        {data.error_message && (
          <div className="p-3 bg-red-500/10 rounded-xl mt-2">
            <p className="text-xs text-red-500 font-medium mb-1">Error</p>
            <p className="text-sm text-red-400">{data.error_message}</p>
          </div>
        )}
      </GlassCard>

      {/* Agent Runs Timeline */}
      <GlassCard className="p-6" hoverGlow={false}>
        <SectionHeader title={`Agent Execution Timeline (${data.agent_runs?.length || 0} invocations)`} />
        <div className="space-y-3">
          {data.agent_runs?.map((ar: SDLCAgentRunDetail) => {
            const quality = ar.self_assessment?.quality_score;
            const duration = ar.started_at && ar.completed_at
              ? ((new Date(ar.completed_at).getTime() - new Date(ar.started_at).getTime()) / 1000).toFixed(1)
              : null;

            return (
              <div key={ar.id} className={cn(
                "p-4 glass-card rounded-xl",
                ar.success ? "border-green-500/20 bg-green-500/5" : "border-red-500/20 bg-red-500/5"
              )}>
                <div className="flex items-center justify-between mb-2">
                  <div className="flex items-center gap-3">
                    {ar.success ? (
                      <CheckCircle size={18} weight="fill" className="text-green-500" />
                    ) : (
                      <XCircle size={18} weight="fill" className="text-red-500" />
                    )}
                    <div>
                      <span className="font-medium">{ar.agent_name}</span>
                      {ar.invocation_number > 1 && (
                        <span className="ml-2 text-xs px-1.5 py-0.5 rounded bg-amber-500/20 text-amber-500">
                          retry #{ar.invocation_number}
                        </span>
                      )}
                    </div>
                  </div>
                  <div className="flex items-center gap-4 text-xs text-muted-foreground">
                    {quality !== undefined && quality !== null && (
                      <span className={cn(
                        "font-mono font-bold",
                        quality >= 8 ? "text-green-500" : quality >= 6 ? "text-amber-500" : "text-red-500"
                      )}>
                        Q:{quality}/10
                      </span>
                    )}
                    <span className="font-mono">{ar.input_tokens?.toLocaleString() || 0} in / {ar.output_tokens?.toLocaleString() || 0} out</span>
                    <span className="font-mono">${ar.cost_usd.toFixed(4)}</span>
                    {duration && <span>{duration}s</span>}
                  </div>
                </div>
                {ar.tools_called.length > 0 && (
                  <div className="flex flex-wrap gap-1 mt-1">
                    {ar.tools_called.map((t, i) => (
                      <span key={i} className="glass-badge-muted font-mono">{t}</span>
                    ))}
                  </div>
                )}
                {ar.error_message && (
                  <p className="text-xs text-red-400 mt-2 truncate">{ar.error_message}</p>
                )}
              </div>
            );
          })}
          {!data.agent_runs?.length && <p className="text-muted-foreground text-center py-4">No agent runs recorded.</p>}
        </div>
      </GlassCard>
    </div>
  );
}

/* ── SDLC: Live Processing View ── */
function SDLCProcessingView() {
  const { data, isLoading } = useQuery({
    queryKey: ["admin-sdlc-processing"],
    queryFn: adminApi.sdlcProcessing,
    refetchInterval: 5000,
  });

  if (isLoading) return <Loading />;

  if (!data?.active_runs?.length) {
    return (
      <GlassCard className="p-12 text-center" hoverGlow={false}>
        <Robot size={48} weight="light" className="text-muted-foreground mx-auto mb-4" />
        <h3 className="font-heading font-semibold text-lg mb-2">No Active Runs</h3>
        <p className="text-muted-foreground text-sm">No SDLC pipeline is currently processing. This view auto-refreshes every 5 seconds.</p>
      </GlassCard>
    );
  }

  const pipelinePhases = [
    "requirements_agent", "design_agent",
    "backend_agent", "frontend_agent", "data_agent", "finance_agent",
    "test_agent", "security_agent", "compliance_agent", "e2e_agent",
    "review_agent", "documentation_agent",
    "deployment_agent", "monitoring_agent",
  ];

  return (
    <div className="space-y-6">
      {data.active_runs.map((run: SDLCProcessingRun) => (
        <GlassCard key={run.run_id} className="p-6" hoverGlow={false}>
          <div className="flex items-center justify-between mb-4">
            <div>
              <h3 className="font-heading font-semibold flex items-center gap-2">
                <CircleNotch size={18} className="animate-spin text-amber-500" />
                Pipeline Running
              </h3>
              <p className="text-sm text-muted-foreground truncate max-w-lg">{run.task_description || run.run_id}</p>
            </div>
            <div className="text-right">
              <p className="text-sm font-mono">
                {run.elapsed_seconds ? `${Math.floor(run.elapsed_seconds)}s elapsed` : "—"}
              </p>
              <p className="text-xs text-muted-foreground uppercase">{run.trigger_source || "—"}</p>
            </div>
          </div>

          {/* Pipeline Progress Bar */}
          <div className="grid grid-cols-7 gap-1 mb-4">
            {pipelinePhases.map((phase) => {
              const detail = run.agent_details.find((d) => d.agent_name === phase);
              const status = detail?.status;
              return (
                <div key={phase} className="relative group">
                  <div className={cn(
                    "h-2 rounded-full transition-colors",
                    status === "completed" && detail?.success ? "bg-green-500" :
                    status === "completed" && !detail?.success ? "bg-red-500" :
                    status === "running" ? "bg-amber-500 animate-pulse" :
                    "bg-muted"
                  )} />
                  <div className="absolute bottom-full left-1/2 -translate-x-1/2 mb-1 hidden group-hover:block z-10 bg-background border rounded px-2 py-1 text-xs whitespace-nowrap shadow-lg">
                    {phase.replace(/_/g, " ")}
                    {status && ` — ${status}`}
                    {detail?.quality_score !== undefined && detail?.quality_score !== null && ` (Q:${detail.quality_score})`}
                  </div>
                </div>
              );
            })}
          </div>

          {/* Agent Details */}
          <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
            {run.agent_details.map((agent) => (
              <div key={agent.agent_name} className={cn(
                "p-2 rounded-lg text-xs",
                agent.status === "completed" && agent.success ? "bg-green-500/10" :
                agent.status === "completed" && !agent.success ? "bg-red-500/10" :
                agent.status === "running" ? "bg-amber-500/10" : "bg-muted/30"
              )}>
                <div className="flex items-center gap-1.5">
                  {agent.status === "completed" && agent.success && <CheckCircle size={12} weight="fill" className="text-green-500" />}
                  {agent.status === "completed" && !agent.success && <XCircle size={12} weight="fill" className="text-red-500" />}
                  {agent.status === "running" && <CircleNotch size={12} className="animate-spin text-amber-500" />}
                  <span className="font-medium truncate">{agent.agent_name.replace(/_agent/, "")}</span>
                </div>
                {agent.cost_usd > 0 && <span className="text-muted-foreground font-mono">${agent.cost_usd.toFixed(4)}</span>}
              </div>
            ))}
          </div>
        </GlassCard>
      ))}
    </div>
  );
}

/* ── SDLC: Agent Run History View ── */
function SDLCAgentHistoryView({ agentName }: { agentName: string }) {
  const [page, setPage] = useState(1);
  const { data, isLoading } = useQuery({
    queryKey: ["admin-sdlc-agent-history", agentName, page],
    queryFn: () => adminApi.sdlcAgentRunHistory(agentName, page),
  });

  if (isLoading) return <Loading />;

  return (
    <div className="space-y-4">
      <GlassCard className="p-6" hoverGlow={false}>
        <SectionHeader title={`${agentName.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase())} — Run History (${data?.total || 0} total)`} />
        {data?.runs?.length ? (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b bg-muted/30 backdrop-blur-sm">
                    <th className="text-left py-2 px-3 font-medium">Run</th>
                    <th className="text-center py-2 px-3 font-medium">Attempt</th>
                    <th className="text-center py-2 px-3 font-medium">Status</th>
                    <th className="text-right py-2 px-3 font-medium">Quality</th>
                    <th className="text-right py-2 px-3 font-medium">Input Tokens</th>
                    <th className="text-right py-2 px-3 font-medium">Output Tokens</th>
                    <th className="text-right py-2 px-3 font-medium">Cost</th>
                    <th className="text-left py-2 px-3 font-medium">Tools</th>
                    <th className="text-left py-2 px-3 font-medium">Date</th>
                  </tr>
                </thead>
                <tbody>
                  {data.runs.map((run) => (
                    <tr key={run.id} className="glass-table-row">
                      <td className="py-2 px-3 font-mono text-xs">#{run.task_run_id}</td>
                      <td className="py-2 px-3 text-center">
                        {run.invocation_number > 1 ? (
                          <span className="text-xs px-1.5 py-0.5 rounded bg-amber-500/20 text-amber-500">#{run.invocation_number}</span>
                        ) : (
                          <span className="text-xs text-muted-foreground">1st</span>
                        )}
                      </td>
                      <td className="py-2 px-3 text-center">
                        {run.success ? (
                          <CheckCircle size={16} weight="fill" className="text-green-500 mx-auto" />
                        ) : (
                          <XCircle size={16} weight="fill" className="text-red-500 mx-auto" />
                        )}
                      </td>
                      <td className="py-2 px-3 text-right">
                        {run.quality_score !== null ? (
                          <span className={cn(
                            "font-mono font-bold",
                            run.quality_score >= 8 ? "text-green-500" :
                            run.quality_score >= 6 ? "text-amber-500" : "text-red-500"
                          )}>
                            {run.quality_score}/10
                          </span>
                        ) : "—"}
                      </td>
                      <td className="py-2 px-3 text-right font-mono text-xs">{run.input_tokens?.toLocaleString() || "—"}</td>
                      <td className="py-2 px-3 text-right font-mono text-xs">{run.output_tokens?.toLocaleString() || "—"}</td>
                      <td className="py-2 px-3 text-right font-mono text-xs">${run.cost_usd.toFixed(4)}</td>
                      <td className="py-2 px-3 text-xs text-muted-foreground">{run.tools_called.length} calls</td>
                      <td className="py-2 px-3 text-xs text-muted-foreground">
                        {run.started_at ? new Date(run.started_at).toLocaleString() : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="flex gap-2 justify-end mt-4">
              <button onClick={() => setPage((p) => Math.max(1, p - 1))} disabled={page === 1} className="btn-outline text-sm px-3 py-1">Prev</button>
              <span className="text-sm text-muted-foreground py-1">Page {page} / {data?.pages || 1}</span>
              <button onClick={() => setPage((p) => p + 1)} disabled={page >= (data?.pages || 1)} className="btn-outline text-sm px-3 py-1">Next</button>
            </div>
          </>
        ) : (
          <p className="text-muted-foreground text-center py-8">No runs recorded for this agent.</p>
        )}
      </GlassCard>
    </div>
  );
}

/* ── Helpers ── */
function Loading() {
  return (
    <div className="flex items-center justify-center py-20">
      <CircleNotch size={32} weight="bold" className="animate-spin text-primary" />
    </div>
  );
}

function StatCard({ label, value, icon: Icon, color }: { label: string; value: number | string; icon: React.ElementType; color?: string }) {
  return (
    <div className="glass-card rounded-2xl p-4">
      <div className="flex items-center gap-3">
        <div className="p-2 bg-muted rounded-xl">
          <Icon size={20} weight="fill" className={color || "text-primary"} />
        </div>
        <div>
          <p className="text-xs text-muted-foreground">{label}</p>
          <p className="text-xl font-heading font-bold">{typeof value === "number" ? value.toLocaleString() : value}</p>
        </div>
      </div>
    </div>
  );
}
