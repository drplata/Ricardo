"use client";

import { useState } from "react";
import Link from "next/link";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  CreditCard,
  Coins,
  CheckCircle,
  Clock,
  Sparkle,
  Lightning,
  Crown,
  FileText,
  DownloadSimple,
  Warning,
  Gift,
  ChartBar,
  CircleNotch,
  Check,
} from "@phosphor-icons/react";
import { useAuthStore, billingApi, contentApi } from "@/lib/api";
import { BillingTier, ContentCreditPackage } from "@/types/api";
import { formatCurrency, cn } from "@/lib/utils";
import { AIProfessorButton } from "@/components/AIProfessorButton";
import { AuthGuard } from "@/components/AuthGuard";
import { AuthenticatedLayout } from "@/components/AuthenticatedLayout";
import { ConfirmDialog } from "@/components/LazyConfirmDialog";
import { useTranslation } from "@/lib/i18n";
import { toast } from "sonner";
import { GlassCard } from "@/components/ui/GlassCard";

// ── Interfaces ──────────────────────────────────────────────────────────

interface CreditAction {
  action: string;
  name: string;
  cost: number;
}

interface UsageItem {
  date: string;
  action: string;
  credits: number;
}

interface BillingInvoice {
  id: string;
  date: number | string | null;
  description: string;
  status: string;
  amount: number;
  pdf_url?: string;
}

interface ApiError {
  response?: { data?: { detail?: string } };
  message?: string;
}

// Fallback credit packages (used while API loads)
const CREDIT_PACKAGES_FALLBACK: ContentCreditPackage[] = [
  { credits: 100, price: 5, discount: 0, popular: false },
  { credits: 500, price: 20, discount: 20, popular: true },
  { credits: 1000, price: 35, discount: 30, popular: false },
  { credits: 5000, price: 150, discount: 40, popular: false },
];

function TierCard({
  tier,
  isCurrentTier,
  onSelect,
  isLoading,
}: {
  tier: BillingTier;
  isCurrentTier: boolean;
  onSelect: () => void;
  isLoading: boolean;
}) {
  const getTierIcon = (name: string) => {
    switch (name.toLowerCase()) {
      case "starter":
        return Lightning;
      case "professional":
        return Crown;
      default:
        return Sparkle;
    }
  };

  const Icon = getTierIcon(tier.name);

  return (
    <GlassCard
      hoverGlow={!isCurrentTier}
      className={cn(
        "relative p-6 transition-all border-2",
        isCurrentTier
          ? "border-primary bg-primary/5"
          : tier.popular
          ? "border-yellow-500/50"
          : "border-transparent hover:border-primary/30"
      )}
    >
      {tier.popular && !isCurrentTier && (
        <div className="absolute -top-3 left-1/2 -translate-x-1/2">
          <span className="glass-badge-amber text-xs font-bold px-3 py-1">
            MOST POPULAR
          </span>
        </div>
      )}

      {isCurrentTier && (
        <div className="absolute -top-3 left-1/2 -translate-x-1/2">
          <span className="glass-badge-purple text-xs font-bold px-3 py-1">
            CURRENT PLAN
          </span>
        </div>
      )}

      <div className="text-center mb-6">
        <div
          className={cn(
            "w-12 h-12 rounded-xl flex items-center justify-center mx-auto mb-3",
            isCurrentTier ? "bg-primary/10" : "bg-muted"
          )}
        >
          <Icon size={24} weight="regular" className={cn(isCurrentTier ? "text-primary" : "text-muted-foreground")} />
        </div>
        <h3 className="text-xl font-bold">{tier.name}</h3>
        <p className="text-sm text-muted-foreground mt-1">{tier.description}</p>
      </div>

      <div className="text-center mb-6">
        <span className="text-4xl font-bold">${tier.monthly_price}</span>
        <span className="text-muted-foreground">/month</span>
        {(tier.yearly_price ?? 0) > 0 && (
          <p className="text-xs text-green-600 mt-1">
            ${(tier.yearly_price! / 12).toFixed(0)}/mo billed yearly (save 20%)
          </p>
        )}
      </div>

      <ul className="space-y-3 mb-6">
        <li className="flex items-center gap-2 text-sm">
          <Check size={16} weight="bold" className="text-green-500 flex-shrink-0" />
          <span>{(tier.credits_per_month ?? 0).toLocaleString()} credits/month</span>
        </li>
        {Array.isArray(tier.features) && tier.features.map((feature: string, i: number) => (
          <li key={i} className="flex items-center gap-2 text-sm">
            <Check size={16} weight="bold" className="text-green-500 flex-shrink-0" />
            <span>{feature}</span>
          </li>
        ))}
        {tier.live_trading_enabled && (
          <li className="flex items-center gap-2 text-sm">
            <Check size={16} weight="bold" className="text-green-500 flex-shrink-0" />
            <span>Live trading enabled</span>
          </li>
        )}
      </ul>

      <button
        onClick={onSelect}
        disabled={isCurrentTier || isLoading}
        className={cn(
          "w-full py-3 rounded-xl font-medium transition-colors",
          isCurrentTier
            ? "bg-muted text-muted-foreground cursor-not-allowed"
            : "btn-accent"
        )}
      >
        {isLoading ? (
          <CircleNotch size={16} weight="bold" className="animate-spin mx-auto" />
        ) : isCurrentTier ? (
          "Current Plan"
        ) : (
          "Select Plan"
        )}
      </button>
    </GlassCard>
  );
}

function CreditPackageCard({
  pkg,
  onPurchase,
  isLoading,
}: {
  pkg: ContentCreditPackage;
  onPurchase: () => void;
  isLoading: boolean;
}) {
  return (
    <GlassCard
      hoverGlow
      className={cn(
        "relative p-6 transition-all border-2",
        pkg.popular ? "border-primary/50" : "border-transparent"
      )}
    >
      {pkg.popular && (
        <div className="absolute -top-3 left-1/2 -translate-x-1/2">
          <span className="glass-badge-purple text-xs font-bold px-3 py-1">
            BEST VALUE
          </span>
        </div>
      )}

      <div className="text-center">
        <div className="flex items-center justify-center gap-2 mb-2">
          <Coins size={20} weight="fill" className="text-yellow-500" />
          <span className="text-2xl font-bold">{(pkg.credits ?? 0).toLocaleString()}</span>
        </div>
        <p className="text-sm text-muted-foreground">credits</p>

        <div className="my-4">
          <span className="text-3xl font-bold">${pkg.price}</span>
          {pkg.discount > 0 && (
            <span className="ml-2 glass-badge-green text-xs font-medium">{pkg.discount}% OFF</span>
          )}
        </div>

        <p className="text-xs text-muted-foreground mb-4">
          ${((pkg.price ?? 0) / (pkg.credits || 1)).toFixed(3)} per credit
        </p>

        <button
          onClick={onPurchase}
          disabled={isLoading}
          className={cn(
            "w-full py-2 rounded-xl font-medium transition-colors",
            pkg.popular
              ? "btn-accent"
              : "bg-muted hover:bg-muted/80"
          )}
        >
          {isLoading ? <CircleNotch size={16} weight="bold" className="animate-spin mx-auto" /> : "Purchase"}
        </button>
      </div>
    </GlassCard>
  );
}

export default function BillingPage() {
  return (
    <AuthGuard>
      <BillingContent />
    </AuthGuard>
  );
}

function BillingContent() {
  const { isAuthenticated } = useAuthStore();
  const queryClient = useQueryClient();
  const [activeTab, setActiveTab] = useState<"subscription" | "credits" | "usage" | "invoices">(
    "subscription"
  );
  const [purchasingTier, setPurchasingTier] = useState<string | null>(null);
  const [purchasingCredits, setPurchasingCredits] = useState<number | null>(null);
  const [showCancelConfirm, setShowCancelConfirm] = useState(false);
  const { t } = useTranslation();

  // Queries
  const { data: subscription, isLoading: subLoading } = useQuery({
    queryKey: ["billing-subscription"],
    queryFn: billingApi.getSubscription,
    enabled: isAuthenticated,
  });

  const { data: tiers, isLoading: tiersLoading } = useQuery({
    queryKey: ["billing-tiers"],
    queryFn: billingApi.getTiers,
    enabled: isAuthenticated,
  });

  const { data: credits, isLoading: creditsLoading } = useQuery({
    queryKey: ["billing-credits"],
    queryFn: billingApi.getCredits,
    enabled: isAuthenticated,
  });

  const { data: creditCosts } = useQuery({
    queryKey: ["credit-costs"],
    queryFn: billingApi.getCreditCosts,
    enabled: isAuthenticated && activeTab === "credits",
  });

  const { data: creditPackagesData } = useQuery({
    queryKey: ["content-credit-packages"],
    queryFn: contentApi.getCreditPackages,
    staleTime: 60 * 60 * 1000,
    enabled: activeTab === "credits",
  });

  const CREDIT_PACKAGES = creditPackagesData?.packages ?? CREDIT_PACKAGES_FALLBACK;

  const { data: usage, isLoading: usageLoading } = useQuery({
    queryKey: ["billing-usage"],
    queryFn: () => billingApi.getUsage(30),
    enabled: isAuthenticated && activeTab === "usage",
  });

  const { data: invoices, isLoading: invoicesLoading } = useQuery({
    queryKey: ["billing-invoices"],
    queryFn: () => billingApi.getInvoices(10),
    enabled: isAuthenticated && activeTab === "invoices",
  });

  // Mutations
  const purchaseCreditsMutation = useMutation({
    mutationFn: billingApi.purchaseCredits,
    onSuccess: (data) => {
      if (data.checkout_url) {
        try {
          const url = new URL(data.checkout_url);
          if (url.hostname.endsWith("stripe.com")) {
            window.location.href = data.checkout_url;
          } else {
            toast.error("Invalid checkout URL. Please try again.");
          }
        } catch {
          toast.error("Invalid checkout URL. Please try again.");
        }
      }
    },
    onSettled: () => {
      setPurchasingCredits(null);
    },
  });

  const subscribeMutation = useMutation({
    mutationFn: billingApi.createSubscription,
    onSuccess: (data) => {
      if (data.checkout_url) {
        try {
          const url = new URL(data.checkout_url);
          if (url.hostname.endsWith("stripe.com")) {
            window.location.href = data.checkout_url;
          } else {
            toast.error("Invalid checkout URL. Please try again.");
          }
        } catch {
          toast.error("Invalid checkout URL. Please try again.");
        }
      }
      queryClient.invalidateQueries({ queryKey: ["billing-subscription"] });
    },
    onError: (err: ApiError) => {
      const detail = err?.response?.data?.detail;
      toast.error(typeof detail === "string" ? detail : "Failed to start subscription. Please try again.");
    },
    onSettled: () => {
      setPurchasingTier(null);
    },
  });

  const cancelMutation = useMutation({
    mutationFn: () => billingApi.cancelSubscription(false),
    onSuccess: () => {
      toast.success("Subscription cancelled.");
      queryClient.invalidateQueries({ queryKey: ["billing-subscription"] });
    },
    onError: (err: ApiError) => {
      const detail = err?.response?.data?.detail;
      toast.error(typeof detail === "string" ? detail : "Failed to cancel subscription. Please contact support.");
    },
  });

  if (!isAuthenticated) {
    return null;
  }

  const tierObj = subscription?.tier && typeof subscription.tier === "object" ? subscription.tier : null;
  const currentTierId = tierObj?.id;
  const creditBalance = credits?.balance || 0;
  const monthlyAllowance = credits?.monthly_allowance || 0;
  const usedThisMonth = credits?.used_this_month || 0;

  return (
    <AuthenticatedLayout titleKey="billing.title">
      <main className="container mx-auto px-4 py-8 max-w-6xl">
        {/* Beta Discount Banner */}
        <GlassCard className="mb-8 p-4 bg-gradient-to-r from-purple-500/10 to-pink-500/10 border border-purple-500/20" hoverGlow={false}>
          <div className="flex items-center gap-3">
            <Gift size={24} weight="fill" className="text-purple-500" />
            <div>
              <p className="font-semibold text-purple-700 dark:text-purple-300">
                Beta Launch Pricing - 80% OFF All Plans!
              </p>
              <p className="text-sm text-muted-foreground">
                Lock in these special rates while they last. Prices will increase after beta.
              </p>
            </div>
          </div>
        </GlassCard>

        {/* Summary Cards */}
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4 mb-8 stagger-in">
          <GlassCard className="p-6" hoverGlow={false}>
            <div className="flex items-center justify-between mb-2">
              <span className="text-sm text-muted-foreground">Current Plan</span>
              <Crown size={20} weight="fill" className="text-yellow-500" />
            </div>
            {subLoading ? (
              <div className="h-8 w-24 rounded-lg shimmer" />
            ) : (
              <>
                <p className="text-2xl font-bold">{tierObj?.name || "Free"}</p>
                <p className="text-sm text-muted-foreground">
                  {tierObj ? `$${tierObj.monthly_price}/mo` : "No charge"}
                </p>
              </>
            )}
          </GlassCard>

          <GlassCard className="p-6" hoverGlow={false}>
            <div className="flex items-center justify-between mb-2">
              <span className="text-sm text-muted-foreground">Status</span>
              {subscription?.status === "active" ? (
                <CheckCircle size={20} weight="fill" className="text-green-500" />
              ) : (
                <Clock size={20} weight="fill" className="text-yellow-500" />
              )}
            </div>
            <p className="text-2xl font-bold capitalize">
              {subscription?.status || "No Subscription"}
            </p>
            {subscription?.current_period_end && (
              <p className="text-sm text-muted-foreground">
                Renews {new Date(subscription.current_period_end).toLocaleDateString()}
              </p>
            )}
          </GlassCard>

          <GlassCard className="p-6" hoverGlow={false}>
            <div className="flex items-center justify-between mb-2">
              <span className="text-sm text-muted-foreground">Credit Balance<AIProfessorButton concept="Credit System" context="Credits are used to pay for AI analyses, backtests, and premium features on the platform" /></span>
              <Coins size={20} weight="fill" className="text-yellow-500" />
            </div>
            {creditsLoading ? (
              <div className="h-8 w-24 rounded-lg shimmer" />
            ) : (
              <>
                <p className="text-2xl font-bold">{creditBalance.toLocaleString()}</p>
                <p className="text-sm text-muted-foreground">
                  {monthlyAllowance > 0 ? `${monthlyAllowance.toLocaleString()}/mo included` : "Pay as you go"}
                </p>
              </>
            )}
          </GlassCard>

          <GlassCard className="p-6" hoverGlow={false}>
            <div className="flex items-center justify-between mb-2">
              <span className="text-sm text-muted-foreground">Used This Month</span>
              <ChartBar size={20} weight="regular" className="text-blue-500" />
            </div>
            {creditsLoading ? (
              <div className="h-8 w-24 rounded-lg shimmer" />
            ) : (
              <>
                <p className="text-2xl font-bold">{usedThisMonth.toLocaleString()}</p>
                {monthlyAllowance > 0 && (
                  <div className="mt-2">
                    <div className="h-2 bg-muted rounded-full overflow-hidden">
                      <div
                        className="h-full bg-primary rounded-full transition-all"
                        style={{ width: `${Math.min(100, (usedThisMonth / monthlyAllowance) * 100)}%` }}
                      />
                    </div>
                    <p className="text-xs text-muted-foreground mt-1">
                      {Math.round((usedThisMonth / monthlyAllowance) * 100)}% of allowance
                    </p>
                  </div>
                )}
              </>
            )}
          </GlassCard>
        </div>

        {/* Low Balance Warning */}
        {creditBalance < 100 && creditBalance > 0 && (
          <GlassCard className="mb-6 p-4 border border-yellow-500/30 flex items-center gap-3" hoverGlow={false}>
            <Warning size={20} weight="regular" className="text-yellow-600" />
            <div>
              <p className="font-medium text-yellow-800 dark:text-yellow-200">Low Credit Balance</p>
              <p className="text-sm text-yellow-700 dark:text-yellow-300">
                You have {creditBalance} credits remaining. Consider purchasing more to avoid interruption.
              </p>
            </div>
          </GlassCard>
        )}

        {/* Tabs */}
        <div className="flex gap-1 p-1 glass-card rounded-2xl mb-8 w-fit" role="tablist" aria-label="Billing">
          {[
            { id: "subscription", label: "Subscription", icon: CreditCard },
            { id: "credits", label: "Credits", icon: Coins },
            { id: "usage", label: "Usage History", icon: ChartBar },
            { id: "invoices", label: "Invoices", icon: FileText },
          ].map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              role="tab"
              aria-selected={activeTab === id}
              aria-controls={`panel-${id}`}
              id={`tab-${id}`}
              onClick={() => setActiveTab(id as typeof activeTab)}
              className={cn(
                "flex items-center gap-2 px-4 py-2 rounded-xl text-sm font-medium transition-colors",
                activeTab === id ? "bg-primary text-primary-foreground shadow-sm" : "hover:bg-white/10"
              )}
            >
              <Icon size={16} weight="regular" />
              {label}
            </button>
          ))}
        </div>

        {/* Tab Content */}
        <div role="tabpanel" id={`panel-${activeTab}`} aria-labelledby={`tab-${activeTab}`} aria-live="polite">
        {activeTab === "subscription" && (
          <div className="space-y-8">
            <div>
              <h2 className="text-2xl font-bold mb-2">Choose Your Plan<AIProfessorButton concept="Subscription Tiers" context="Different subscription levels offering varying amounts of monthly credits and features" /></h2>
              <p className="text-muted-foreground">
                Select the plan that best fits your investment needs
              </p>
            </div>

            {tiersLoading ? (
              <div className="flex justify-center py-12">
                <CircleNotch size={32} weight="regular" className="animate-spin text-primary" />
              </div>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6 stagger-in">
                {tiers?.tiers?.map((tier: BillingTier) => (
                  <TierCard
                    key={tier.id}
                    tier={tier}
                    isCurrentTier={tier.id === currentTierId}
                    onSelect={() => {
                      setPurchasingTier(tier.id);
                      subscribeMutation.mutate(tier.id);
                    }}
                    isLoading={purchasingTier === tier.id && subscribeMutation.isPending}
                  />
                ))}
              </div>
            )}

            {/* Cancel Subscription */}
            {subscription?.has_subscription && (
              <div className="border-t border-border/50 pt-8">
                <h3 className="font-semibold mb-4">Manage Subscription</h3>
                <GlassCard className="flex items-center justify-between p-4" hoverGlow={false}>
                  <div>
                    <p className="font-medium">Cancel Subscription</p>
                    <p className="text-sm text-muted-foreground">
                      Your subscription will remain active until the end of the billing period
                    </p>
                  </div>
                  <button
                    onClick={() => setShowCancelConfirm(true)}
                    disabled={cancelMutation.isPending}
                    className="px-4 py-2 rounded-xl border border-destructive text-destructive hover:bg-destructive/10 transition-colors"
                  >
                    {cancelMutation.isPending ? (
                      <CircleNotch size={16} weight="bold" className="animate-spin" />
                    ) : (
                      "Cancel Plan"
                    )}
                  </button>
                </GlassCard>
              </div>
            )}
          </div>
        )}

        {activeTab === "credits" && (
          <div className="space-y-8">
            <div>
              <h2 className="text-2xl font-bold mb-2">Purchase Credits</h2>
              <p className="text-muted-foreground">
                Buy additional credits for analyses, backtests, and premium features
              </p>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 stagger-in">
              {CREDIT_PACKAGES.map((pkg) => (
                <CreditPackageCard
                  key={pkg.credits}
                  pkg={pkg}
                  onPurchase={() => {
                    setPurchasingCredits(pkg.credits);
                    purchaseCreditsMutation.mutate(pkg.credits);
                  }}
                  isLoading={purchasingCredits === pkg.credits && purchaseCreditsMutation.isPending}
                />
              ))}
            </div>

            {/* Credit Costs Reference */}
            {creditCosts && (
              <div className="mt-8">
                <h3 className="font-semibold mb-4">Credit Costs Reference<AIProfessorButton concept="Credit Costs" context="How many credits each feature costs — AI analysis, backtesting, portfolio risk analysis, etc." /></h3>
                <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4 stagger-in">
                  {Object.entries(creditCosts.categories || {}).map(([category, rawActions]) => {
                    const actions = rawActions as CreditAction[];
                    return (
                    <GlassCard key={category} className="p-4" hoverGlow={false}>
                      <h4 className="font-medium capitalize mb-3">{category.replace("_", " ")}</h4>
                      <ul className="space-y-2">
                        {actions.slice(0, 5).map((action: CreditAction) => (
                          <li key={action.action} className="flex justify-between text-sm">
                            <span className="text-muted-foreground">{action.name}</span>
                            <span className="font-medium">{action.cost} credits</span>
                          </li>
                        ))}
                      </ul>
                    </GlassCard>
                    );
                  })}
                </div>
              </div>
            )}
          </div>
        )}

        {activeTab === "usage" && (
          <div className="space-y-6">
            <div>
              <h2 className="text-2xl font-bold mb-2">Usage History</h2>
              <p className="text-muted-foreground">Your credit usage over the last 30 days</p>
            </div>

            {usageLoading ? (
              <div className="flex justify-center py-12">
                <CircleNotch size={32} weight="regular" className="animate-spin text-primary" />
              </div>
            ) : (usage?.usage?.length ?? 0) > 0 ? (
              <GlassCard className="overflow-x-auto" hoverGlow={false}>
                <table className="w-full">
                  <thead>
                    <tr className="border-b border-border/50">
                      <th className="text-left p-4 font-medium text-muted-foreground text-xs uppercase tracking-wider">Date</th>
                      <th className="text-left p-4 font-medium text-muted-foreground text-xs uppercase tracking-wider">Action</th>
                      <th className="text-right p-4 font-medium text-muted-foreground text-xs uppercase tracking-wider">Credits Used</th>
                    </tr>
                  </thead>
                  <tbody>
                    {usage?.usage?.map((item: UsageItem, i: number) => (
                      <tr key={i} className="glass-table-row">
                        <td className="p-4 text-muted-foreground">
                          {new Date(item.date).toLocaleDateString()}
                        </td>
                        <td className="p-4">{item.action}</td>
                        <td className="p-4 text-right font-medium">{item.credits}</td>
                      </tr>
                    ))}
                  </tbody>
                  <tfoot>
                    <tr className="border-t border-border/50">
                      <td colSpan={2} className="p-4 font-medium">
                        Total
                      </td>
                      <td className="p-4 text-right font-bold">{usage?.total_credits_used ?? 0}</td>
                    </tr>
                  </tfoot>
                </table>
              </GlassCard>
            ) : (
              <div className="text-center py-12 text-muted-foreground">
                <ChartBar size={48} weight="regular" className="mx-auto mb-4 opacity-50" />
                <p>No usage history yet</p>
                <p className="text-sm">Your credit usage will appear here</p>
              </div>
            )}
          </div>
        )}

        {activeTab === "invoices" && (
          <div className="space-y-6">
            <div>
              <h2 className="text-2xl font-bold mb-2">Invoices</h2>
              <p className="text-muted-foreground">Your billing history and receipts</p>
            </div>

            {invoicesLoading ? (
              <div className="flex justify-center py-12">
                <CircleNotch size={32} weight="regular" className="animate-spin text-primary" />
              </div>
            ) : (invoices?.invoices?.length ?? 0) > 0 ? (
              <GlassCard className="overflow-x-auto" hoverGlow={false}>
                <table className="w-full">
                  <thead>
                    <tr className="border-b border-border/50">
                      <th className="text-left p-4 font-medium text-muted-foreground text-xs uppercase tracking-wider">Date</th>
                      <th className="text-left p-4 font-medium text-muted-foreground text-xs uppercase tracking-wider">Description</th>
                      <th className="text-left p-4 font-medium text-muted-foreground text-xs uppercase tracking-wider">Status</th>
                      <th className="text-right p-4 font-medium text-muted-foreground text-xs uppercase tracking-wider">Amount</th>
                      <th className="text-right p-4 font-medium text-muted-foreground text-xs uppercase tracking-wider">Receipt</th>
                    </tr>
                  </thead>
                  <tbody>
                    {invoices?.invoices?.map((invoice: BillingInvoice) => (
                      <tr key={invoice.id} className="glass-table-row">
                        <td className="p-4 text-muted-foreground">
                          {invoice.date
                            ? new Date(
                                typeof invoice.date === "number"
                                  ? invoice.date * 1000
                                  : invoice.date
                              ).toLocaleDateString()
                            : "—"}
                        </td>
                        <td className="p-4">{invoice.description}</td>
                        <td className="p-4">
                          <span
                            className={cn(
                              invoice.status === "paid"
                                ? "glass-badge-green"
                                : "glass-badge-amber"
                            )}
                          >
                            {invoice.status}
                          </span>
                        </td>
                        <td className="p-4 text-right font-medium">
                          ${(invoice.amount ?? 0).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                        </td>
                        <td className="p-4 text-right">
                          {invoice.pdf_url && (
                            <a
                              href={invoice.pdf_url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="text-primary hover:underline inline-flex items-center gap-1"
                            >
                              <DownloadSimple size={16} weight="regular" />
                              PDF
                            </a>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </GlassCard>
            ) : (
              <div className="text-center py-12 text-muted-foreground">
                <FileText size={48} weight="regular" className="mx-auto mb-4 opacity-50" />
                <p>No invoices yet</p>
                <p className="text-sm">Your invoices will appear here after your first payment</p>
              </div>
            )}
          </div>
        )}
        </div>
      </main>

      <ConfirmDialog
        open={showCancelConfirm}
        onConfirm={() => {
          cancelMutation.mutate();
          setShowCancelConfirm(false);
        }}
        onCancel={() => setShowCancelConfirm(false)}
        title="Cancel Subscription"
        description="Your subscription will remain active until the end of the current billing period. After that, you'll be moved to the free tier."
        confirmLabel="Yes, Cancel"
        cancelLabel="Keep Subscription"
        variant="warning"
        isPending={cancelMutation.isPending}
      />
    </AuthenticatedLayout>
  );
}
