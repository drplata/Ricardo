"use client";

import { AIProfessorButton } from "@/components/AIProfessorButton";
import { EmptyState } from "@/components/ui/EmptyState";
import {
  Warning,
  CheckCircle,
  XCircle,
  Minus,
  Newspaper,
  ShieldWarning,
  Brain,
  ArrowSquareOut,
  TrendUp,
  TrendDown,
  Info,
} from "@phosphor-icons/react";
import type { SentimentData, SentimentNewsItem, Headline } from "../types";

interface SentimentTabProps {
  data: SentimentData | null;
}

/** Normalised sentiment label — backend sends "sentiment_label", legacy sends "overall_sentiment". */
function getSentimentLabel(data: SentimentData): string {
  return (
    data.sentiment_label || data.overall_sentiment || "neutral"
  ).toUpperCase();
}

function sentimentColor(score: number): string {
  if (score > 0.15) return "text-green-600 dark:text-green-400";
  if (score < -0.15) return "text-red-600 dark:text-red-400";
  return "text-yellow-600 dark:text-yellow-400";
}

function sentimentBg(label: string): string {
  const l = label.toLowerCase();
  if (l === "positive" || l === "bullish")
    return "bg-green-500/10 dark:bg-green-500/15 border-green-500";
  if (l === "negative" || l === "bearish")
    return "bg-red-500/10 dark:bg-red-500/15 border-red-500";
  return "bg-yellow-500/10 dark:bg-yellow-500/15 border-yellow-500";
}

const SEVERITY_CONFIG: Record<string, { bg: string; text: string; label: string }> = {
  critical: { bg: "bg-red-600/15 dark:bg-red-600/25", text: "text-red-700 dark:text-red-400", label: "CRITICAL" },
  high: { bg: "bg-red-500/10 dark:bg-red-500/20", text: "text-red-600 dark:text-red-400", label: "HIGH" },
  medium: { bg: "bg-orange-500/10 dark:bg-orange-500/20", text: "text-orange-600 dark:text-orange-400", label: "MEDIUM" },
};

/**
 * Sentiment analysis tab — overall sentiment, panic alerts, per-article
 * FinBERT analysis, confidence meter, model transparency.
 */
export function SentimentTab({ data }: SentimentTabProps) {
  if (!data) {
    return (
      <EmptyState
        icon={<Warning size={32} />}
        title="No sentiment data"
        description="Sentiment analysis data is not yet available. Run an analysis first."
      />
    );
  }

  const label = getSentimentLabel(data);
  const isPositive = label === "POSITIVE" || label === "BULLISH";
  const isNegative = label === "NEGATIVE" || label === "BEARISH";
  const score = data.sentiment_score ?? 0;
  const confidence = data.confidence ?? 0;
  const newsItems: SentimentNewsItem[] = data.news_items ?? [];
  const panicDetected = data.panic_detected ?? false;
  const panicSeverity = data.panic_severity ?? "none";
  const panicKeywords = data.panic_keywords ?? [];
  const modelUsed = data.model_used ?? "textblob";
  const newsAnalyzed = data.news_analyzed ?? newsItems.length;

  // Legacy fallback headlines (if news_items is empty but recent_headlines exists)
  const legacyHeadlines: Headline[] = data.recent_headlines ?? [];

  return (
    <div role="tabpanel" id="tabpanel-sentiment" aria-labelledby="tab-sentiment" className="space-y-6">

      {/* ── Panic Alert Banner ── */}
      {panicDetected && panicSeverity !== "none" && (
        <div
          className={`p-4 rounded-lg border-l-4 ${
            SEVERITY_CONFIG[panicSeverity]?.bg ?? "bg-orange-500/10"
          } border-red-500`}
          role="alert"
        >
          <div className="flex items-start gap-3">
            <ShieldWarning size={28} weight="fill" className={SEVERITY_CONFIG[panicSeverity]?.text ?? "text-red-600"} />
            <div>
              <p className={`font-bold text-lg ${SEVERITY_CONFIG[panicSeverity]?.text ?? "text-red-600"}`}>
                ⚠️ Panic Signal Detected — {SEVERITY_CONFIG[panicSeverity]?.label ?? panicSeverity.toUpperCase()} Severity
              </p>
              <div className="flex flex-wrap gap-2 mt-2">
                {panicKeywords.map((kw, i) => (
                  <span
                    key={i}
                    className="px-2 py-0.5 rounded-full text-xs font-semibold bg-red-500/20 text-red-700 dark:text-red-300"
                  >
                    {kw}
                  </span>
                ))}
              </div>
              <p className="text-sm text-muted-foreground mt-2">
                These keywords were detected in recent news articles and may signal elevated risk.
              </p>
            </div>
          </div>
        </div>
      )}

      {/* ── Overall Sentiment Banner ── */}
      <div className={`p-4 rounded-lg border-l-4 ${sentimentBg(label)}`}>
        <div className="flex items-center justify-between flex-wrap gap-4">
          <div className="flex items-center gap-3">
            {isPositive ? (
              <CheckCircle size={28} weight="regular" className="text-green-600 dark:text-green-400" />
            ) : isNegative ? (
              <XCircle size={28} weight="regular" className="text-red-600 dark:text-red-400" />
            ) : (
              <Minus size={28} weight="regular" className="text-yellow-600 dark:text-yellow-400" />
            )}
            <div>
              <span className="text-xl font-bold text-foreground">{label}</span>
              <AIProfessorButton concept="Sentiment Analysis" context="FinBERT NLP sentiment analysis of news articles" size="sm" />
            </div>
          </div>
          <div className="flex items-center gap-6">
            {typeof score === "number" && (
              <div className="text-right">
                <p className="text-xs text-muted-foreground uppercase tracking-wider">Score</p>
                <p className={`text-2xl font-bold ${sentimentColor(score)}`}>
                  {(score * 100).toFixed(0)}%
                </p>
              </div>
            )}
            {confidence > 0 && (
              <div className="text-right">
                <p className="text-xs text-muted-foreground uppercase tracking-wider">Confidence</p>
                <p className="text-2xl font-bold text-foreground">{confidence.toFixed(0)}%</p>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* ── Stats Row ── */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
        <div className="glass-card rounded-xl p-4 text-center">
          <Newspaper size={20} weight="regular" className="mx-auto mb-1 text-muted-foreground" />
          <p className="text-xs text-muted-foreground">Articles Analyzed</p>
          <p className="text-xl font-bold text-foreground">{newsAnalyzed}</p>
        </div>
        <div className="glass-card rounded-xl p-4 text-center">
          <Brain size={20} weight="regular" className="mx-auto mb-1 text-muted-foreground" />
          <p className="text-xs text-muted-foreground">NLP Model</p>
          <p className="text-xl font-bold text-foreground capitalize">{modelUsed}</p>
        </div>
        {typeof data.news_sentiment === "number" && (
          <div className="glass-card rounded-xl p-4 text-center">
            <p className="text-xs text-muted-foreground">News Sentiment</p>
            <p className={`text-xl font-bold ${sentimentColor(data.news_sentiment)}`}>
              {(data.news_sentiment * 100).toFixed(0)}%
            </p>
          </div>
        )}
        {typeof data.social_sentiment === "number" && (
          <div className="glass-card rounded-xl p-4 text-center">
            <p className="text-xs text-muted-foreground">Social Sentiment</p>
            <p className={`text-xl font-bold ${sentimentColor(data.social_sentiment)}`}>
              {(data.social_sentiment * 100).toFixed(0)}%
            </p>
          </div>
        )}
      </div>

      {/* ── Sentiment Distribution Bar ── */}
      {newsItems.length > 0 && (() => {
        const pos = newsItems.filter((n) => (n.sentiment_score ?? 0) > 0.1).length;
        const neg = newsItems.filter((n) => (n.sentiment_score ?? 0) < -0.1).length;
        const neu = newsItems.length - pos - neg;
        const total = newsItems.length;
        return (
          <div>
            <h4 className="text-sm font-semibold text-foreground uppercase tracking-wider mb-3">
              Sentiment Distribution
            </h4>
            <div className="flex rounded-full overflow-hidden h-3 bg-muted">
              {pos > 0 && (
                <div
                  className="bg-green-500 transition-all"
                  style={{ width: `${(pos / total) * 100}%` }}
                  title={`Positive: ${pos}`}
                />
              )}
              {neu > 0 && (
                <div
                  className="bg-yellow-500 transition-all"
                  style={{ width: `${(neu / total) * 100}%` }}
                  title={`Neutral: ${neu}`}
                />
              )}
              {neg > 0 && (
                <div
                  className="bg-red-500 transition-all"
                  style={{ width: `${(neg / total) * 100}%` }}
                  title={`Negative: ${neg}`}
                />
              )}
            </div>
            <div className="flex justify-between mt-1 text-xs text-muted-foreground">
              <span className="flex items-center gap-1">
                <span className="w-2 h-2 rounded-full bg-green-500 inline-block" />
                Positive ({pos})
              </span>
              <span className="flex items-center gap-1">
                <span className="w-2 h-2 rounded-full bg-yellow-500 inline-block" />
                Neutral ({neu})
              </span>
              <span className="flex items-center gap-1">
                <span className="w-2 h-2 rounded-full bg-red-500 inline-block" />
                Negative ({neg})
              </span>
            </div>
          </div>
        );
      })()}

      {/* ── Per-Article Sentiment Cards ── */}
      {newsItems.length > 0 && (
        <div>
          <h4 className="text-sm font-semibold text-foreground uppercase tracking-wider mb-3 flex items-center gap-2">
            <Newspaper size={16} weight="regular" />
            Analyzed Articles ({newsItems.length})
            <AIProfessorButton concept="FinBERT Sentiment" context="Per-article sentiment scores from FinBERT NLP model" size="sm" />
          </h4>
          <div className="space-y-3">
            {newsItems.map((item, i) => {
              const articleScore = item.sentiment_score ?? 0;
              const articleLabel = (item.sentiment_label ?? "neutral").toLowerCase();
              const isArticlePositive = articleLabel === "positive";
              const isArticleNegative = articleLabel === "negative";
              const hasPanic = item.panic_keywords && item.panic_keywords.length > 0;

              return (
                <div
                  key={i}
                  className={`glass-card rounded-xl p-4 border-l-4 transition-colors ${
                    hasPanic
                      ? "border-red-500"
                      : isArticlePositive
                        ? "border-green-500"
                        : isArticleNegative
                          ? "border-red-400"
                          : "border-yellow-500"
                  }`}
                >
                  <div className="flex items-start justify-between gap-4">
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2 mb-1">
                        {isArticlePositive ? (
                          <TrendUp size={16} weight="bold" className="text-green-600 dark:text-green-400 flex-shrink-0" />
                        ) : isArticleNegative ? (
                          <TrendDown size={16} weight="bold" className="text-red-600 dark:text-red-400 flex-shrink-0" />
                        ) : (
                          <Minus size={16} weight="bold" className="text-yellow-600 dark:text-yellow-400 flex-shrink-0" />
                        )}
                        <p className="text-foreground font-medium leading-snug truncate">
                          {item.title || "Untitled article"}
                        </p>
                      </div>
                      <div className="flex flex-wrap items-center gap-3 text-xs text-muted-foreground mt-1">
                        {item.source && <span>{item.source}</span>}
                        {item.date && <span>{item.date}</span>}
                        {item.model_used && (
                          <span className="px-1.5 py-0.5 rounded bg-primary/10 text-primary text-[10px] font-semibold uppercase">
                            {item.model_used}
                          </span>
                        )}
                      </div>
                      {hasPanic && (
                        <div className="flex flex-wrap gap-1.5 mt-2">
                          {item.panic_keywords!.map((kw, j) => (
                            <span key={j} className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-red-500/20 text-red-700 dark:text-red-300">
                              ⚠ {kw}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                    <div className="flex items-center gap-3 flex-shrink-0">
                      <div className="text-right">
                        <p className={`text-lg font-bold ${sentimentColor(articleScore)}`}>
                          {(articleScore * 100).toFixed(0)}%
                        </p>
                        <p className={`text-xs capitalize ${sentimentColor(articleScore)}`}>{articleLabel}</p>
                      </div>
                      {item.url && (
                        <a
                          href={item.url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="p-1.5 rounded-lg hover:bg-muted transition-colors"
                          aria-label={`Open article: ${item.title}`}
                        >
                          <ArrowSquareOut size={16} weight="regular" className="text-muted-foreground" />
                        </a>
                      )}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* ── Legacy Headlines (fallback when news_items is empty) ── */}
      {newsItems.length === 0 && legacyHeadlines.length > 0 && (
        <div>
          <h4 className="text-sm font-semibold text-foreground uppercase tracking-wider mb-3">Recent Headlines</h4>
          <div className="space-y-2">
            {legacyHeadlines.slice(0, 8).map((headline, i) => {
              const title = typeof headline === "string" ? headline : headline.title;
              const source = typeof headline === "string" ? undefined : headline.source;
              return (
                <div key={i} className="p-3 glass-card rounded-xl">
                  <p className="text-foreground font-medium">{title || String(headline)}</p>
                  {source && <p className="text-xs text-muted-foreground mt-1">{source}</p>}
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* ── Key Topics ── */}
      {data.key_topics && data.key_topics.length > 0 && (
        <div>
          <h4 className="text-sm font-semibold text-foreground uppercase tracking-wider mb-3">Key Topics</h4>
          <div className="flex flex-wrap gap-2">
            {data.key_topics.map((topic: string, i: number) => (
              <span key={i} className="glass-badge-purple rounded-full text-sm">
                {topic}
              </span>
            ))}
          </div>
        </div>
      )}

      {/* ── Summary ── */}
      {data.summary && (
        <div className="glass-card rounded-xl p-4">
          <h4 className="text-sm font-semibold text-foreground mb-2 flex items-center gap-2">
            Sentiment Summary
            <AIProfessorButton concept="AI Sentiment Summary" context="How the AI summarizes news sentiment for a stock" size="sm" />
          </h4>
          <p className="text-muted-foreground leading-relaxed">{data.summary}</p>
        </div>
      )}

      {/* ── Model Transparency Footer ── */}
      <div className="flex items-center gap-2 text-xs text-muted-foreground pt-2 border-t border-border">
        <Info size={14} weight="regular" />
        <span>
          Analysis powered by{" "}
          <span className="font-semibold capitalize">{modelUsed}</span>
          {modelUsed === "finbert" && " (finance-tuned BERT)"}
          {modelUsed === "textblob" && " (lightweight NLP fallback)"}
          {" · "}
          {newsAnalyzed} article{newsAnalyzed !== 1 ? "s" : ""} analyzed
          {confidence > 0 && ` · ${confidence.toFixed(0)}% confidence`}
        </span>
      </div>
    </div>
  );
}
