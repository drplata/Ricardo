"use client";

import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Key,
  Plus,
  Trash,
  ArrowsClockwise,
  Copy,
  Eye,
  EyeSlash,
  ShieldCheck,
  CheckCircle,
  CircleNotch,
  WarningCircle,
  Clock,
  Warning,
} from "@phosphor-icons/react";
import { apiKeysApi, useAuthStore } from "@/lib/api";
import { ApiKeyInfo, ApiKeyCreateResponse } from "@/types/api";
import { AuthenticatedLayout } from "@/components/AuthenticatedLayout";
import { GlassCard, PageHeader, SectionHeader } from "@/components/ui/GlassCard";
import { useTranslation } from "@/lib/i18n";
import { cn, formatDate } from "@/lib/utils";
import { AIProfessorButton } from "@/components/AIProfessorButton";
import { AuthGuard } from "@/components/AuthGuard";
import { toast } from "sonner";

// ── Types ───────────────────────────────────────────────────────────────

type ApiKey = ApiKeyInfo;

const SCOPE_BUNDLES = [
  { id: "read_only", label: "Read Only", desc: "Read access to portfolio, analysis, market data" },
  { id: "trading", label: "Trading", desc: "Read/write portfolio, market data, paper trading" },
  { id: "full_access", label: "Full Access", desc: "All scopes except live trading and admin" },
];

// ── Page ────────────────────────────────────────────────────────────────

export default function ApiKeysPage() {
  return (
    <AuthGuard>
      <ApiKeysContent />
    </AuthGuard>
  );
}

function ApiKeysContent() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();

  // ── State ───────────────────────────────────────────────────────────
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [showInactive, setShowInactive] = useState(false);
  const [newKeyResult, setNewKeyResult] = useState<ApiKeyCreateResponse | null>(null);
  const [confirmDelete, setConfirmDelete] = useState<string | null>(null);
  const [confirmRevoke, setConfirmRevoke] = useState<string | null>(null);
  const [newKey, setNewKey] = useState({
    name: "",
    scope_bundle: "read_only",
    expires_in_days: 90,
  });

  // ── Queries ─────────────────────────────────────────────────────────
  const { data: keysData, isLoading } = useQuery({
    queryKey: ["api-keys", showInactive],
    queryFn: () => apiKeysApi.list(!showInactive),
  });

  const keys: ApiKey[] = Array.isArray(keysData) ? keysData : [];

  // ── Mutations ───────────────────────────────────────────────────────
  const createMutation = useMutation({
    mutationFn: () =>
      apiKeysApi.create({
        name: newKey.name,
        scope_bundle: newKey.scope_bundle,
        expires_in_days: newKey.expires_in_days,
      }),
    onSuccess: (data) => {
      setNewKeyResult(data);
      setShowCreateForm(false);
      setNewKey({ name: "", scope_bundle: "read_only", expires_in_days: 90 });
      queryClient.invalidateQueries({ queryKey: ["api-keys"] });
      toast.success("API key created — save it now!");
    },
    onError: () => toast.error("Failed to create API key"),
  });

  const rotateMutation = useMutation({
    mutationFn: (keyId: string) => apiKeysApi.rotate(keyId),
    onSuccess: (data) => {
      setNewKeyResult(data);
      queryClient.invalidateQueries({ queryKey: ["api-keys"] });
      toast.success("API key rotated — save the new key!");
    },
    onError: () => toast.error("Failed to rotate key"),
  });

  const revokeMutation = useMutation({
    mutationFn: (keyId: string) => apiKeysApi.revoke(keyId),
    onSuccess: () => {
      setConfirmRevoke(null);
      queryClient.invalidateQueries({ queryKey: ["api-keys"] });
      toast.success("API key revoked");
    },
    onError: () => toast.error("Failed to revoke key"),
  });

  const deleteMutation = useMutation({
    mutationFn: (keyId: string) => apiKeysApi.delete(keyId),
    onSuccess: () => {
      setConfirmDelete(null);
      queryClient.invalidateQueries({ queryKey: ["api-keys"] });
      toast.success("API key deleted");
    },
    onError: () => toast.error("Failed to delete key"),
  });

  const copyToClipboard = (text: string) => {
    navigator.clipboard.writeText(text);
    toast.success("Copied to clipboard");
  };

  return (
    <AuthenticatedLayout>
      <div className="max-w-5xl mx-auto space-y-6 py-8 px-4">
        {/* Header */}
        <PageHeader
          title="API Keys"
          subtitle="Manage programmatic access to your account"
          actions={
            <div className="flex items-center gap-3">
              <AIProfessorButton
                concept="API Keys"
                context="Create and manage API keys for programmatic access to your account. Keys can have different permission levels."
              />
              <button
                onClick={() => {
                  setShowCreateForm(!showCreateForm);
                  setNewKeyResult(null);
                }}
                className="btn-accent px-4 py-2 flex items-center gap-2 text-sm font-semibold"
              >
                <Plus size={18} /> New Key
              </button>
            </div>
          }
        />

        {/* New Key Display (shown after creation) */}
        {newKeyResult && (
          <GlassCard hoverGlow={false} className="p-6 border-amber-500/30 space-y-4">
            <div className="flex items-start gap-3">
              <Warning size={24} className="text-amber-400 shrink-0 mt-0.5" />
              <div>
                <h3 className="font-semibold text-amber-400">
                  Save your API key now
                </h3>
                <p className="text-sm text-muted-foreground">
                  This key will only be displayed once. Store it securely — you
                  won&apos;t be able to see it again.
                </p>
              </div>
            </div>
            <div className="flex items-center gap-2 p-3 rounded-2xl bg-muted font-mono text-sm">
              <code className="flex-1 break-all text-foreground">{newKeyResult.api_key}</code>
              <button
                onClick={() => copyToClipboard(newKeyResult.api_key)}
                className="btn-icon hover:bg-primary/10 hover:text-primary shrink-0"
                title="Copy to clipboard"
              >
                <Copy size={18} />
              </button>
            </div>
            <button
              onClick={() => setNewKeyResult(null)}
              className="text-sm text-primary hover:underline"
            >
              I&apos;ve saved my key
            </button>
          </GlassCard>
        )}

        {/* Create Form */}
        {showCreateForm && (
          <GlassCard hoverGlow={false} className="p-6 space-y-4 border-primary/30">
            <SectionHeader title="Create New API Key" />

            <div className="space-y-4">
              {/* Name */}
              <div className="space-y-2">
                <label className="text-sm font-medium text-muted-foreground">
                  Key Name
                </label>
                <input
                  type="text"
                  placeholder="e.g. My Trading Bot"
                  value={newKey.name}
                  onChange={(e) =>
                    setNewKey({ ...newKey, name: e.target.value })
                  }
                  className="glass-input w-full"
                  maxLength={100}
                />
              </div>

              {/* Scope Bundle */}
              <div className="space-y-2">
                <label className="text-sm font-medium text-muted-foreground">
                  Permissions
                </label>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 stagger-in">
                  {SCOPE_BUNDLES.map((sb) => (
                    <button
                      key={sb.id}
                      onClick={() =>
                        setNewKey({ ...newKey, scope_bundle: sb.id })
                      }
                      className={cn(
                        "p-3 rounded-2xl text-left transition-all",
                        newKey.scope_bundle === sb.id
                          ? "glass-card border-primary bg-primary/5 ring-1 ring-primary"
                          : "glass-card hover:border-primary/40"
                      )}
                    >
                      <p className="font-medium text-sm text-foreground">{sb.label}</p>
                      <p className="text-xs text-muted-foreground mt-0.5">
                        {sb.desc}
                      </p>
                    </button>
                  ))}
                </div>
              </div>

              {/* Expiration */}
              <div className="space-y-2">
                <label className="text-sm font-medium text-muted-foreground">
                  Expires In
                </label>
                <select
                  value={newKey.expires_in_days}
                  onChange={(e) =>
                    setNewKey({
                      ...newKey,
                      expires_in_days: parseInt(e.target.value),
                    })
                  }
                  className="glass-input w-full sm:w-48"
                >
                  <option value={30}>30 days</option>
                  <option value={90}>90 days</option>
                  <option value={180}>180 days</option>
                  <option value={365}>1 year</option>
                </select>
              </div>
            </div>

            <div className="flex gap-2">
              <button
                onClick={() => createMutation.mutate()}
                disabled={createMutation.isPending || !newKey.name.trim()}
                className="btn-accent px-5 py-2 text-sm flex items-center gap-2 disabled:opacity-50"
              >
                {createMutation.isPending ? (
                  <CircleNotch size={14} className="animate-spin" />
                ) : (
                  <Key size={14} />
                )}
                Create Key
              </button>
              <button
                onClick={() => setShowCreateForm(false)}
                className="btn-outline px-4 py-2 text-sm"
              >
                Cancel
              </button>
            </div>
          </GlassCard>
        )}

        {/* Keys List */}
        <GlassCard hoverGlow={false} className="p-6 space-y-4">
          <SectionHeader
            title="Your API Keys"
            action={
              <label className="flex items-center gap-2 text-sm cursor-pointer text-muted-foreground">
                <input
                  type="checkbox"
                  checked={showInactive}
                  onChange={(e) => setShowInactive(e.target.checked)}
                  className="rounded border-border"
                />
                Show revoked
              </label>
            }
          />

          {isLoading ? (
            <div className="space-y-3">
              {Array.from({ length: 3 }).map((_, i) => (
                <div
                  key={i}
                  className="h-20 rounded-2xl bg-muted animate-pulse"
                />
              ))}
            </div>
          ) : keys.length === 0 ? (
            <div className="text-center py-12 text-muted-foreground">
              <Key size={48} className="mx-auto mb-3 opacity-40" />
              <p className="text-foreground">No API keys yet</p>
              <p className="text-sm mt-1">
                Create a key to access the API programmatically
              </p>
            </div>
          ) : (
            <div className="divide-y divide-border">
              {keys.map((key) => (
                <div key={key.key_id} className="py-4 space-y-2 glass-table-row">
                  <div className="flex items-center justify-between gap-4">
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <p className="font-medium text-sm text-foreground">{key.name}</p>
                        {key.is_active ? (
                          <span className="glass-badge-green inline-flex items-center gap-1">
                            <CheckCircle size={10} weight="fill" /> Active
                          </span>
                        ) : (
                          <span className="glass-badge-red inline-flex items-center gap-1">
                            <WarningCircle size={10} weight="fill" /> Revoked
                          </span>
                        )}
                      </div>
                      <div className="flex items-center gap-2 text-xs text-muted-foreground mt-1">
                        <code className="bg-muted px-1.5 py-0.5 rounded">
                          {key.key_prefix}...
                        </code>
                        <span>·</span>
                        <span>Created {formatDate(key.created_at)}</span>
                        {key.expires_at && (
                          <>
                            <span>·</span>
                            <span>Expires {formatDate(key.expires_at)}</span>
                          </>
                        )}
                        {key.last_used_at && (
                          <>
                            <span>·</span>
                            <span>Last used {formatDate(key.last_used_at)}</span>
                          </>
                        )}
                        <span>·</span>
                        <span>{key.usage_count} uses</span>
                      </div>
                    </div>

                    {key.is_active && (
                      <div className="flex items-center gap-1 shrink-0">
                        <button
                          onClick={() => rotateMutation.mutate(key.key_id)}
                          disabled={rotateMutation.isPending}
                          className="btn-icon hover:bg-primary/10 hover:text-primary"
                          title="Rotate key"
                        >
                          <ArrowsClockwise size={16} />
                        </button>

                        {confirmRevoke === key.key_id ? (
                          <div className="flex items-center gap-1">
                            <button
                              onClick={() => revokeMutation.mutate(key.key_id)}
                              className="px-2 py-1 text-xs rounded-2xl bg-amber-500/10 text-amber-400 hover:bg-amber-500/20"
                            >
                              Confirm
                            </button>
                            <button
                              onClick={() => setConfirmRevoke(null)}
                              className="px-2 py-1 text-xs rounded-2xl hover:bg-muted text-muted-foreground"
                            >
                              Cancel
                            </button>
                          </div>
                        ) : (
                          <button
                            onClick={() => setConfirmRevoke(key.key_id)}
                            className="btn-icon hover:bg-amber-500/10 hover:text-amber-400"
                            title="Revoke key"
                          >
                            <EyeSlash size={16} />
                          </button>
                        )}

                        {confirmDelete === key.key_id ? (
                          <div className="flex items-center gap-1">
                            <button
                              onClick={() => deleteMutation.mutate(key.key_id)}
                              className="px-2 py-1 text-xs rounded-2xl bg-destructive/10 text-destructive hover:bg-destructive/20"
                            >
                              Delete
                            </button>
                            <button
                              onClick={() => setConfirmDelete(null)}
                              className="px-2 py-1 text-xs rounded-2xl hover:bg-muted text-muted-foreground"
                            >
                              Cancel
                            </button>
                          </div>
                        ) : (
                          <button
                            onClick={() => setConfirmDelete(key.key_id)}
                            className="btn-icon hover:bg-destructive/10 hover:text-destructive"
                            title="Delete key"
                          >
                            <Trash size={16} />
                          </button>
                        )}
                      </div>
                    )}
                  </div>

                  {/* Scopes */}
                  <div className="flex flex-wrap gap-1.5">
                    {key.scopes.map((scope) => (
                      <span
                        key={scope}
                        className="glass-badge-muted inline-flex items-center gap-1"
                      >
                        <ShieldCheck size={10} />
                        {scope}
                      </span>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          )}
        </GlassCard>

        {/* Usage Guide */}
        <GlassCard hoverGlow={false} className="p-6 space-y-3">
          <SectionHeader title="Quick Start" />
          <p className="text-sm text-muted-foreground">
            Use your API key in the <code className="bg-muted px-1 py-0.5 rounded text-xs text-foreground">X-API-Key</code> header:
          </p>
          <div className="bg-muted rounded-2xl p-4 font-mono text-xs overflow-x-auto text-foreground">
            <pre>{`curl -H "X-API-Key: si_your_key_here" \\
  ${typeof window !== "undefined" ? window.location.origin : ""}/api/v1/portfolios`}</pre>
          </div>
        </GlassCard>
      </div>
    </AuthenticatedLayout>
  );
}
