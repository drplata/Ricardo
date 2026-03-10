"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { analysisApi } from "@/lib/api";
import type { CompanyDescriptionResponse } from "@/types/api";
import {
  SparkleIcon,
  ArrowClockwise,
  CaretDown,
  CaretUp,
} from "@phosphor-icons/react/dist/ssr";

interface CompanyDescriptionProps {
  ticker: string;
}

export default function CompanyDescription({ ticker }: CompanyDescriptionProps) {
  const [expanded, setExpanded] = useState(false);
  const [forceRefresh, setForceRefresh] = useState(false);

  const {
    data,
    isLoading,
    isFetching,
    error,
    refetch,
  } = useQuery<CompanyDescriptionResponse>({
    queryKey: ["companyDescription", ticker, forceRefresh],
    queryFn: () => analysisApi.companyDescription(ticker, forceRefresh),
    enabled: !!ticker && expanded,
    staleTime: 30 * 60 * 1000, // 30 min client-side stale (server caches 30 days)
    retry: 1,
  });

  const handleRefresh = () => {
    setForceRefresh(true);
    refetch().finally(() => setForceRefresh(false));
  };

  return (
    <div
      className="card border border-border/50 rounded-lg overflow-hidden"
      data-testid="company-description"
    >
      {/* Header — always visible */}
      <button
        type="button"
        className="w-full flex items-center justify-between px-4 py-3 hover:bg-accent/30 transition-colors"
        onClick={() => setExpanded(!expanded)}
        aria-expanded={expanded}
        aria-controls="company-desc-body"
        data-testid="company-description-toggle"
      >
        <div className="flex items-center gap-2">
          <SparkleIcon size={18} className="text-primary" />
          <span className="font-medium text-sm">AI Company Overview</span>
          {data?.cached && (
            <span className="text-xs text-muted-foreground bg-muted px-1.5 py-0.5 rounded">
              Cached
            </span>
          )}
        </div>
        {expanded ? <CaretUp size={16} /> : <CaretDown size={16} />}
      </button>

      {/* Body — expandable */}
      {expanded && (
        <div
          id="company-desc-body"
          className="px-4 pb-4 border-t border-border/30"
          data-testid="company-description-body"
        >
          {isLoading || isFetching ? (
            <div className="py-6 text-center" data-testid="company-description-loading">
              <div className="animate-spin inline-block w-5 h-5 border-2 border-current border-t-transparent rounded-full mb-2" />
              <p className="text-sm text-muted-foreground">
                {forceRefresh
                  ? "Regenerating company overview..."
                  : "Generating AI company overview..."}
              </p>
            </div>
          ) : error ? (
            <div className="py-4 text-center" data-testid="company-description-error">
              <p className="text-sm text-destructive">
                Failed to load company overview.
              </p>
              <button
                type="button"
                className="mt-2 text-xs text-primary hover:underline"
                onClick={() => refetch()}
              >
                Retry
              </button>
            </div>
          ) : data?.error ? (
            <div className="py-4 text-center" data-testid="company-description-ai-error">
              <p className="text-sm text-destructive">{data.error}</p>
            </div>
          ) : data?.description ? (
            <div className="pt-3">
              {/* Description text */}
              <div
                className="prose prose-sm dark:prose-invert max-w-none text-sm leading-relaxed"
                data-testid="company-description-text"
              >
                {data.description.split("\n\n").map((paragraph, i) => (
                  <p key={i} className="mb-3 last:mb-0">
                    {paragraph}
                  </p>
                ))}
              </div>

              {/* Footer metadata */}
              <div className="mt-4 pt-3 border-t border-border/30 flex items-center justify-between text-xs text-muted-foreground">
                <div className="flex items-center gap-3">
                  {data.ai_provider && (
                    <span data-testid="company-description-provider">
                      {data.ai_provider}
                      {data.model_used ? ` · ${data.model_used}` : ""}
                    </span>
                  )}
                  {data.generated_at && (
                    <span data-testid="company-description-date">
                      {new Date(data.generated_at).toLocaleDateString()}
                    </span>
                  )}
                </div>
                <button
                  type="button"
                  className="flex items-center gap-1 hover:text-primary transition-colors"
                  onClick={handleRefresh}
                  disabled={isFetching}
                  title="Regenerate description"
                  data-testid="company-description-refresh"
                >
                  <ArrowClockwise
                    size={14}
                    className={isFetching ? "animate-spin" : ""}
                  />
                  Refresh
                </button>
              </div>
            </div>
          ) : (
            <div className="py-4 text-center text-sm text-muted-foreground">
              No description available.
            </div>
          )}
        </div>
      )}
    </div>
  );
}
