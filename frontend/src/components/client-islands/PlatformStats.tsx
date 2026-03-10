"use client";

import { useQuery } from "@tanstack/react-query";
import { marketApi } from "@/lib/api";

const fallback = {
  tradable_assets: 8000,
  strategies_count: 87,
  options_strategies: 15,
  valuation_models: 10,
};

export function PlatformStats() {
  const { data: stats = fallback } = useQuery({
    queryKey: ["platform-stats"],
    queryFn: () => marketApi.platformStats(),
    staleTime: 30 * 60 * 1000, // 30 minutes — platform stats rarely change
  });

  return (
    <section className="py-20">
      <div className="container mx-auto px-4">
        <div className="grid md:grid-cols-3 gap-8 text-center">
          <div>
            <div className="display-number mb-2">{(stats.tradable_assets ?? 0).toLocaleString()}+</div>
            <div className="text-muted-foreground font-medium">Tradable Assets</div>
          </div>
          <div>
            <div className="display-number mb-2">{stats.strategies_count}+</div>
            <div className="text-muted-foreground font-medium">Investment Strategies</div>
          </div>
          <div>
            <div className="display-number mb-2">{stats.options_strategies}+</div>
            <div className="text-muted-foreground font-medium">Options Strategies</div>
          </div>
        </div>
      </div>
    </section>
  );
}
