"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Plus, X, CircleNotch, MagnifyingGlass, CurrencyDollar } from "@phosphor-icons/react";
import { portfolioApi, strategyApi, useAuthStore } from "@/lib/api";
import { formatCurrency, cn } from "@/lib/utils";
import { AuthGuard } from "@/components/AuthGuard";
import { PageHeader, SectionHeader } from "@/components/ui/GlassCard";
import { toast } from "sonner";

export default function NewPortfolioPage() {
  return (
    <AuthGuard>
      <NewPortfolioContent />
    </AuthGuard>
  );
}

function NewPortfolioContent() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const { isAuthenticated } = useAuthStore();

  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [capital, setCapital] = useState("");
  const [selectedStrategies, setSelectedStrategies] = useState<number[]>([]);
  const [searchQuery, setSearchQuery] = useState("");

  const { data: strategiesData, isLoading: loadingStrategies } = useQuery({
    queryKey: ["strategies"],
    queryFn: strategyApi.list,
    enabled: isAuthenticated,
  });

  const createMutation = useMutation({
    mutationFn: portfolioApi.create,
    onSuccess: async (data) => {
      queryClient.invalidateQueries({ queryKey: ["portfolios"] });

      // If strategies were selected, trigger AI allocation suggestion
      if (selectedStrategies.length > 0 && data.id) {
        try {
          toast.success("Portfolio created! Generating AI allocation...");
          const suggestions = await portfolioApi.suggestAllocation(
            String(data.id),
            selectedStrategies.map(String),
          );
          if (suggestions.total_tickers > 0) {
            toast.success(
              `AI suggested ${suggestions.total_tickers} tickers across ${suggestions.strategies_used.length} strategies`,
            );
          }
        } catch {
          // Allocation suggestion is best-effort; don't block navigation
          toast.success("Portfolio created! AI allocation will be available shortly.");
        }
      } else {
        toast.success("Portfolio created successfully!");
      }

      router.push("/portfolios");
    },
    onError: (error: unknown) => {
      const message = error instanceof Error ? error.message : "Failed to create portfolio";
      toast.error(message);
    },
  });

  const strategies = strategiesData?.strategies || [];
  const filteredStrategies = strategies.filter((s) =>
    s.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
    s.slug?.toLowerCase().includes(searchQuery.toLowerCase())
  );

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();

    if (!name.trim()) {
      toast.error("Portfolio name is required");
      return;
    }

    if (!capital || parseFloat(capital) <= 0) {
      toast.error("Please enter a valid capital amount");
      return;
    }

    createMutation.mutate({
      name: name.trim(),
      description: description.trim() || undefined,
      capital: parseFloat(capital),
      strategy_ids: selectedStrategies.map(String),
    });
  };

  const toggleStrategy = (strategyId: number) => {
    setSelectedStrategies((prev) =>
      prev.includes(strategyId)
        ? prev.filter((id) => id !== strategyId)
        : [...prev, strategyId]
    );
  };

  return (
    <div className="min-h-screen bg-background p-6">
      <div className="max-w-3xl mx-auto">
        {/* Header */}
        <div className="flex items-center space-x-4 mb-8">
          <Link href="/portfolios" className="btn-outline p-2" aria-label="Back to portfolios">
            <ArrowLeft className="h-5 w-5" />
          </Link>
          <PageHeader
            title="Create Portfolio"
            subtitle="Set up a new investment portfolio"
          />
        </div>

        <form onSubmit={handleSubmit} className="space-y-6 stagger-in">
          {/* Basic Info Card */}
          <div className="glass-card rounded-2xl p-6">
            <SectionHeader title="Portfolio Details" />

            <div className="space-y-4">
              <div>
                <label className="block text-sm font-medium mb-1">
                  Portfolio Name *
                </label>
                <input
                  type="text"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="e.g., My Growth Portfolio"
                  className="glass-input w-full"
                  required
                />
              </div>

              <div>
                <label className="block text-sm font-medium mb-1">
                  Description
                </label>
                <textarea
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  placeholder="Optional description for your portfolio"
                  className="glass-input w-full h-24 resize-none"
                />
              </div>

              <div>
                <label className="block text-sm font-medium mb-1">
                  Starting Capital *
                </label>
                <div className="relative">
                  <CurrencyDollar className="absolute left-3 top-1/2 -translate-y-1/2 h-5 w-5 text-muted-foreground" />
                  <input
                    type="number"
                    value={capital}
                    onChange={(e) => setCapital(e.target.value)}
                    placeholder="10000"
                    min="1"
                    step="0.01"
                    className="glass-input w-full pl-10"
                    required
                  />
                </div>
              </div>
            </div>
          </div>

          {/* Strategy Selection */}
          <div className="glass-card rounded-2xl p-6">
            <SectionHeader title="Select Strategies (Optional)" />
            <p className="text-sm text-muted-foreground mb-4">
              Choose investment strategies to follow with this portfolio
            </p>

            {/* Search */}
            <div className="relative mb-4">
              <MagnifyingGlass className="absolute left-3 top-1/2 -translate-y-1/2 h-5 w-5 text-muted-foreground" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search strategies..."
                className="glass-input w-full pl-10"
              />
            </div>

            {/* Selected Strategies */}
            {selectedStrategies.length > 0 && (
              <div className="flex flex-wrap gap-2 mb-4">
                {selectedStrategies.map((id) => {
                  const strategy = strategies.find((s) => s.id === id);
                  return strategy ? (
                    <span
                      key={id}
                      className="glass-badge-purple inline-flex items-center"
                    >
                      {strategy.name}
                      <button
                        type="button"
                        onClick={() => toggleStrategy(id)}
                        className="ml-2 hover:bg-white/20 rounded-full p-0.5"
                        aria-label={`Remove strategy ${strategy.name}`}
                      >
                        <X className="h-3 w-3" />
                      </button>
                    </span>
                  ) : null;
                })}
              </div>
            )}

            {/* Strategy List */}
            {loadingStrategies ? (
              <div className="flex justify-center py-8">
                <CircleNotch className="h-6 w-6 animate-spin text-primary" />
              </div>
            ) : (
              <div className="max-h-64 overflow-y-auto space-y-2 rounded-2xl border border-border p-2">
                {filteredStrategies.length === 0 ? (
                  <p className="text-center py-4 text-muted-foreground">
                    No strategies found
                  </p>
                ) : (
                  filteredStrategies.slice(0, 20).map((strategy) => (
                    <button
                      key={strategy.id}
                      type="button"
                      onClick={() => toggleStrategy(strategy.id)}
                      className={cn(
                        "w-full flex items-center justify-between p-3 rounded-2xl text-left transition-colors",
                        selectedStrategies.includes(strategy.id)
                          ? "bg-primary/10 border-primary border"
                          : "hover:bg-muted border border-transparent"
                      )}
                    >
                      <div>
                        <p className="font-medium">{strategy.name}</p>
                        <p className="text-sm text-muted-foreground">
                          {strategy.risk_profile || strategy.type || "Strategy"}
                        </p>
                      </div>
                      {selectedStrategies.includes(strategy.id) && (
                        <div className="h-5 w-5 bg-primary rounded-full flex items-center justify-center">
                          <svg className="h-3 w-3 text-white" fill="currentColor" viewBox="0 0 20 20">
                            <path fillRule="evenodd" d="M16.707 5.293a1 1 0 010 1.414l-8 8a1 1 0 01-1.414 0l-4-4a1 1 0 011.414-1.414L8 12.586l7.293-7.293a1 1 0 011.414 0z" clipRule="evenodd" />
                          </svg>
                        </div>
                      )}
                    </button>
                  ))
                )}
              </div>
            )}
          </div>

          {/* Submit */}
          <div className="flex space-x-4">
            <Link href="/portfolios" className="btn-outline flex-1 text-center">
              Cancel
            </Link>
            <button
              type="submit"
              disabled={createMutation.isPending}
              className="btn-accent flex-1"
            >
              {createMutation.isPending ? (
                <>
                  <CircleNotch className="h-5 w-5 mr-2 animate-spin" />
                  Creating...
                </>
              ) : (
                <>
                  <Plus className="h-5 w-5 mr-2" />
                  Create Portfolio
                </>
              )}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
