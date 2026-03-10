"use client";

import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import {
  ArrowLeft,
  GearSix,
  ArrowsClockwise,
  CurrencyDollar,
  Pulse,
  Plus,
  Trash,
  CheckCircle,
  CircleNotch,
  ToggleLeft,
  ToggleRight,
} from "@phosphor-icons/react";
import { portfolioApi, investmentApi } from "@/lib/api";
import { AuthenticatedLayout } from "@/components/AuthenticatedLayout";
import { AuthGuard } from "@/components/AuthGuard";
import { PageHeader } from "@/components/ui/GlassCard";
import { useTranslation } from "@/lib/i18n";
import { cn, formatCurrency } from "@/lib/utils";
import { toast } from "sonner";

type Tab = "drip" | "recurring";

export default function PortfolioSettingsPage() {
  return (
    <AuthGuard>
      <PortfolioSettingsContent />
    </AuthGuard>
  );
}

function PortfolioSettingsContent() {
  const { t } = useTranslation();
  const [activeTab, setActiveTab] = useState<Tab>("drip");

  const tabs: { id: Tab; label: string; icon: React.ElementType }[] = [
    { id: "drip", label: t("portfolio_settings.drip_title"), icon: ArrowsClockwise },
    { id: "recurring", label: t("portfolio_settings.recurring_title"), icon: Pulse },
  ];

  return (
    <AuthenticatedLayout titleKey="portfolio_settings.title">
      <div className="min-h-screen bg-background">
        <div className="glass-card rounded-none border-x-0 border-t-0 px-6 py-4">
          <div className="mx-auto max-w-3xl">
            <Link
              href="/portfolios"
              className="mb-3 flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground transition-colors"
            >
              <ArrowLeft size={16} /> {t("common.back")}
            </Link>
            <div className="flex items-center gap-2">
              <GearSix size={24} className="text-primary" weight="fill" />
              <PageHeader
                title={t("portfolio_settings.title")}
                subtitle={t("portfolio_settings.subtitle")}
              />
            </div>
          </div>
        </div>

        <div className="mx-auto max-w-3xl px-6 py-6 stagger-in">
          {/* Tab Bar */}
          <div className="mb-6 flex gap-2 border-b border-border pb-4">
            {tabs.map((tab) => {
              const Icon = tab.icon;
              const isSelected = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  onClick={() => setActiveTab(tab.id)}
                  className={cn(
                    "flex items-center gap-2 rounded-2xl px-4 py-2 text-sm font-medium transition-colors",
                    isSelected
                      ? "bg-primary text-primary-foreground"
                      : "bg-muted/50 hover:bg-muted"
                  )}
                >
                  <Icon size={16} weight={isSelected ? "fill" : "regular"} />
                  {tab.label}
                </button>
              );
            })}
          </div>

          {activeTab === "drip" && <DRIPSettings />}
          {activeTab === "recurring" && <RecurringSettings />}
        </div>
      </div>
    </AuthenticatedLayout>
  );
}

/* ========================================================================== */
/*  DRIP Settings                                                              */
/* ========================================================================== */

function DRIPSettings() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();

  const { data: portfoliosData, isLoading: loadingPortfolios } = useQuery({
    queryKey: ["portfolios"],
    queryFn: () => portfolioApi.list(),
  });

  const portfolios = portfoliosData?.portfolios ?? [];
  const [selectedPortfolioId, setSelectedPortfolioId] = useState<number | null>(null);

  const portfolioId = selectedPortfolioId ?? portfolios[0]?.id ?? null;

  const { data: dripConfig, isLoading: loadingDrip } = useQuery({
    queryKey: ["drip-config", portfolioId],
    queryFn: () => investmentApi.getDRIP(portfolioId!),
    enabled: portfolioId != null,
  });

  const mutation = useMutation({
    mutationFn: (config: { is_enabled: boolean; mode: string }) =>
      investmentApi.setDRIP(portfolioId!, config),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["drip-config", portfolioId] });
      toast.success(t("portfolio_settings.drip_saved"));
    },
    onError: () => toast.error(t("common.error_occurred")),
  });

  const isEnabled = dripConfig?.is_enabled ?? false;
  const mode = dripConfig?.mode ?? "same_position";

  if (loadingPortfolios) {
    return <div className="animate-pulse h-40 rounded-xl bg-muted/30" />;
  }

  if (portfolios.length === 0) {
    return (
      <div className="glass-card rounded-2xl p-8 text-center">
        <CurrencyDollar size={40} className="mx-auto text-muted-foreground/30" />
        <p className="mt-3 text-muted-foreground">{t("portfolio_settings.no_portfolios")}</p>
        <Link href="/portfolios/new" className="mt-2 inline-block text-primary hover:underline text-sm">
          {t("portfolios.create_portfolio")}
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Portfolio Selector */}
      <div>
        <label className="block text-sm font-medium mb-2">{t("portfolio_settings.select_portfolio")}</label>
        <select
          value={portfolioId ?? ""}
          onChange={(e) => setSelectedPortfolioId(Number(e.target.value))}
          className="glass-input w-full"
        >
          {portfolios.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name} — {formatCurrency(p.total_value)}
            </option>
          ))}
        </select>
      </div>

      {loadingDrip ? (
        <div className="animate-pulse h-32 rounded-xl bg-muted/30" />
      ) : (
        <div className="glass-card rounded-2xl p-6 space-y-5">
          <div className="flex items-center justify-between">
            <div>
              <h3 className="font-semibold">{t("portfolio_settings.drip_enable")}</h3>
              <p className="text-sm text-muted-foreground mt-0.5">
                {t("portfolio_settings.drip_description")}
              </p>
            </div>
            <button
              onClick={() => mutation.mutate({ is_enabled: !isEnabled, mode })}
              disabled={mutation.isPending}
              className="text-primary"
            >
              {isEnabled ? (
                <ToggleRight size={40} weight="fill" className="text-green-400" />
              ) : (
                <ToggleLeft size={40} weight="regular" className="text-muted-foreground" />
              )}
            </button>
          </div>

          {isEnabled && (
            <div>
              <label className="block text-sm font-medium mb-2">
                {t("portfolio_settings.drip_mode_label")}
              </label>
              <div className="flex gap-3">
                {[
                  { value: "same_position", label: t("portfolio_settings.drip_same_stock") },
                  { value: "strategy_allocation", label: t("portfolio_settings.drip_strategy") },
                ].map((opt) => (
                  <button
                    key={opt.value}
                    onClick={() => mutation.mutate({ is_enabled: true, mode: opt.value })}
                    className={cn(
                      "flex-1 rounded-2xl border px-4 py-3 text-sm font-medium transition-colors",
                      mode === opt.value
                        ? "border-primary bg-primary/10 text-primary"
                        : "border-border bg-background text-muted-foreground hover:bg-muted/50"
                    )}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>
            </div>
          )}

          {mutation.isSuccess && (
            <div className="glass-badge-green inline-flex items-center gap-2">
              <CheckCircle size={16} /> {t("portfolio_settings.drip_saved")}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

/* ========================================================================== */
/*  Recurring Investments                                                       */
/* ========================================================================== */

function RecurringSettings() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [showForm, setShowForm] = useState(false);

  const { data: portfoliosData } = useQuery({
    queryKey: ["portfolios"],
    queryFn: () => portfolioApi.list(),
  });
  const portfolios = portfoliosData?.portfolios ?? [];

  const { data: recurringData, isLoading } = useQuery({
    queryKey: ["recurring-investments"],
    queryFn: () => investmentApi.listRecurring(),
  });

  const deleteMutation = useMutation({
    mutationFn: (id: number) => investmentApi.deleteRecurring(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["recurring-investments"] });
      toast.success(t("portfolio_settings.recurring_deleted"));
    },
  });

  const investments = recurringData?.recurring_investments ?? [];

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h3 className="font-semibold">{t("portfolio_settings.recurring_title")}</h3>
          <p className="text-sm text-muted-foreground">{t("portfolio_settings.recurring_description")}</p>
        </div>
        <button
          onClick={() => setShowForm(!showForm)}
          className="btn-accent flex items-center gap-1"
        >
          <Plus size={16} /> {t("portfolio_settings.recurring_add")}
        </button>
      </div>

      {showForm && (
        <RecurringForm
          portfolios={portfolios}
          onCreated={() => {
            setShowForm(false);
            queryClient.invalidateQueries({ queryKey: ["recurring-investments"] });
          }}
        />
      )}

      {isLoading ? (
        <div className="animate-pulse space-y-3">
          {[1, 2].map((i) => (
            <div key={i} className="h-20 rounded-xl bg-muted/30" />
          ))}
        </div>
      ) : investments.length === 0 ? (
        <div className="glass-card rounded-2xl p-8 text-center">
          <Pulse size={40} className="mx-auto text-muted-foreground/30" />
          <p className="mt-3 text-muted-foreground">{t("portfolio_settings.recurring_empty")}</p>
        </div>
      ) : (
        <div className="space-y-3 stagger-in">
          {investments.map((ri) => (
            <div
              key={ri.id}
              className="glass-card flex items-center justify-between rounded-2xl p-4"
            >
              <div>
                <div className="flex items-center gap-2">
                  <span className="font-semibold">{formatCurrency(ri.amount)}</span>
                  <span className="glass-badge-purple capitalize">
                    {ri.frequency}
                  </span>
                  <span className={ri.is_active ? "glass-badge-green" : "glass-badge-red"}>
                    {ri.is_active ? t("common.active") : t("common.inactive")}
                  </span>
                </div>
                <div className="mt-1 flex items-center gap-4 text-xs text-muted-foreground">
                  {ri.next_execution_date && (
                    <span>
                      {t("portfolio_settings.recurring_next")}: {new Date(ri.next_execution_date).toLocaleDateString()}
                    </span>
                  )}
                  <span>
                    {t("portfolio_settings.recurring_total_invested")}: {formatCurrency(ri.total_invested)}
                  </span>
                  <span>{ri.execution_count} executions</span>
                </div>
              </div>
              <button
                onClick={() => deleteMutation.mutate(ri.id)}
                disabled={deleteMutation.isPending}
                className="rounded-2xl p-2 text-muted-foreground hover:bg-red-500/10 hover:text-red-400 transition-colors"
              >
                <Trash size={18} />
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

/* ========================================================================== */
/*  Recurring Investment Form                                                   */
/* ========================================================================== */

interface RecurringFormProps {
  portfolios: Array<{ id: number; name: string; total_value: number }>;
  onCreated: () => void;
}

function RecurringForm({ portfolios, onCreated }: RecurringFormProps) {
  const { t } = useTranslation();
  const [portfolioId, setPortfolioId] = useState(portfolios[0]?.id ?? 0);
  const [amount, setAmount] = useState("");
  const [frequency, setFrequency] = useState("monthly");

  const mutation = useMutation({
    mutationFn: () =>
      investmentApi.createRecurring({
        portfolio_id: portfolioId,
        amount: parseFloat(amount),
        frequency,
      }),
    onSuccess: () => {
      toast.success(t("portfolio_settings.recurring_created"));
      onCreated();
    },
    onError: () => toast.error(t("common.error_occurred")),
  });

  return (
    <div className="glass-card rounded-2xl border-primary/30 p-5 space-y-4">
      <h4 className="font-medium">{t("portfolio_settings.recurring_new")}</h4>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <div>
          <label className="block text-xs font-medium text-muted-foreground mb-1">
            {t("portfolio_settings.select_portfolio")}
          </label>
          <select
            value={portfolioId}
            onChange={(e) => setPortfolioId(Number(e.target.value))}
            className="glass-input w-full"
          >
            {portfolios.map((p) => (
              <option key={p.id} value={p.id}>{p.name}</option>
            ))}
          </select>
        </div>

        <div>
          <label className="block text-xs font-medium text-muted-foreground mb-1">
            {t("portfolio_settings.recurring_amount")}
          </label>
          <div className="relative">
            <CurrencyDollar size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
            <input
              type="number"
              min="1"
              step="1"
              value={amount}
              onChange={(e) => setAmount(e.target.value)}
              placeholder="100"
              className="glass-input w-full pl-8"
            />
          </div>
        </div>

        <div>
          <label className="block text-xs font-medium text-muted-foreground mb-1">
            {t("portfolio_settings.recurring_frequency")}
          </label>
          <select
            value={frequency}
            onChange={(e) => setFrequency(e.target.value)}
            className="glass-input w-full"
          >
            <option value="weekly">{t("portfolio_settings.freq_weekly")}</option>
            <option value="biweekly">{t("portfolio_settings.freq_biweekly")}</option>
            <option value="monthly">{t("portfolio_settings.freq_monthly")}</option>
          </select>
        </div>
      </div>

      <div className="flex justify-end gap-2">
        <button
          onClick={onCreated}
          className="rounded-2xl px-4 py-2 text-sm text-muted-foreground hover:text-foreground transition-colors"
        >
          {t("common.cancel")}
        </button>
        <button
          onClick={() => mutation.mutate()}
          disabled={mutation.isPending || !amount || parseFloat(amount) <= 0}
          className="btn-accent flex items-center gap-1 disabled:opacity-50"
        >
          {mutation.isPending ? (
            <CircleNotch size={16} className="animate-spin" />
          ) : (
            <CheckCircle size={16} />
          )}
          {t("common.save")}
        </button>
      </div>
    </div>
  );
}
