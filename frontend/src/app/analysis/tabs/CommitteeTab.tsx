"use client";

import { useState, useCallback } from "react";
import { useMutation } from "@tanstack/react-query";
import { analysisApi } from "@/lib/api";
import { useStreaming } from "@/hooks/useStreaming";
import {
  Warning,
  ArrowsClockwise,
  Sparkle,
  Lightning,
  Pulse,
  Users,
  XCircle,
} from "@phosphor-icons/react";
import type { AgentOpinion, DebateEntry, ApiError } from "../types";

interface CommitteeTabProps {
  symbol: string;
  analysisAction?: string;
}

/**
 * AI Investment Committee tab — streaming quick opinion + full committee debate.
 */
export function CommitteeTab({ symbol, analysisAction }: CommitteeTabProps) {
  const [action, setAction] = useState<"buy" | "sell" | "hold">("buy");
  const [context, setContext] = useState("");

  const committeeMutation = useMutation({
    mutationFn: () => analysisApi.committee(symbol, action, context || undefined),
  });

  // Streaming quick AI opinion
  const {
    content: streamContent,
    status: streamStatus,
    error: streamError,
    statusMessage: streamStatusMessage,
    startStream,
    abort: abortStream,
    reset: resetStream,
  } = useStreaming({
    onError: (err) => console.error("Stream error:", err),
  });

  const handleQuickOpinion = useCallback(() => {
    resetStream();
    startStream("/analysis/stream", {
      prompt: `You are an expert investment analyst. Give a concise but thorough opinion on whether to ${action.toUpperCase()} ${symbol} stock right now. Cover key fundamental strengths/weaknesses, technical setup, sentiment, and your overall recommendation with a confidence level. ${context ? `Additional context: ${context}` : ""}`,
      system_prompt:
        "You are a senior investment analyst at a top-tier financial firm. Be specific, data-driven, and actionable. Format your response with clear sections using markdown headers.",
      max_tokens: 2000,
      temperature: 0.7,
    });
  }, [symbol, action, context, startStream, resetStream]);

  if (!symbol) {
    return (
      <div className="text-center py-8 text-muted-foreground">
        Select a stock to convene the AI Committee
      </div>
    );
  }

  return (
    <div role="tabpanel" id="tabpanel-committee" aria-labelledby="tab-committee" className="space-y-6">
      {/* ── Streaming Quick AI Analysis ── */}
      <div className="glass-card rounded-2xl p-6">
        <div className="flex items-start gap-4">
          <div className="p-3 bg-blue-500/15 dark:bg-blue-500/20 rounded-lg">
            <Lightning className="w-8 h-8 text-blue-600 dark:text-blue-400" />
          </div>
          <div className="flex-1">
            <h3 className="text-lg font-semibold text-foreground">Quick AI Opinion</h3>
            <p className="text-muted-foreground mt-1">
              Get a streaming AI analysis that appears in real-time — no waiting for the full response.
            </p>
            <p className="text-sm text-blue-600 dark:text-blue-400 mt-2 font-medium">
              ⚡ Cost: 3 credits • Streams live
            </p>
          </div>
        </div>

        {/* Quick Opinion Button */}
        <div className="mt-4 flex gap-3">
          <button
            onClick={handleQuickOpinion}
            disabled={streamStatus === "streaming"}
            className="px-6 py-3 btn-accent rounded-lg font-semibold disabled:opacity-50 disabled:cursor-not-allowed flex items-center gap-2"
          >
            {streamStatus === "streaming" ? (
              <>
                <Pulse size={20} weight="regular" className="animate-pulse" />
                Streaming...
              </>
            ) : (
              <>
                <Lightning size={20} weight="fill" />
                Quick {action.toUpperCase()} Opinion for {symbol}
              </>
            )}
          </button>
          {streamStatus === "streaming" && (
            <button
              onClick={abortStream}
              className="px-4 py-3 glass-badge-red rounded-lg font-medium hover:opacity-80"
            >
              Stop
            </button>
          )}
        </div>

        {/* Streaming Error */}
        {streamStatus === "error" && (
          <div className="mt-4 glass-card rounded-xl border border-red-300 dark:border-red-700 p-4">
            <div className="flex items-center gap-2">
              <Warning size={18} weight="regular" className="text-red-500 flex-shrink-0" />
              <p className="text-red-700 dark:text-red-400 text-sm font-medium">
                {streamError || "Failed to get AI opinion"}
              </p>
            </div>
            <button
              onClick={handleQuickOpinion}
              className="mt-3 px-4 py-2 glass-badge-red rounded-lg text-sm font-medium hover:opacity-80 transition-colors"
            >
              Try Again
            </button>
          </div>
        )}

        {/* Streaming Content */}
        {(streamContent || streamStatus === "streaming") && (
          <div className="mt-4 glass-card rounded-xl p-4">
            <div className="flex items-center gap-2 mb-3">
              <Sparkle size={16} weight="fill" className="text-primary" />
              <span className="text-sm font-medium text-primary">
                {streamStatus === "streaming" ? "AI is thinking..." : "AI Analysis"}
              </span>
              {streamStatus === "streaming" && (
                <span className="inline-block w-2 h-4 bg-primary animate-pulse rounded-sm" />
              )}
            </div>
            {streamStatus === "streaming" && streamStatusMessage && (
              <p className="text-sm text-muted-foreground mb-3 animate-pulse">
                {streamStatusMessage}
              </p>
            )}
            <div className="prose prose-sm max-w-none text-foreground whitespace-pre-wrap dark:prose-invert">
              {streamContent}
              {streamStatus === "streaming" && (
                <span className="inline-block w-1.5 h-4 bg-primary animate-pulse ml-0.5 align-text-bottom" />
              )}
            </div>
          </div>
        )}
      </div>

      {/* ── Committee Intro ── */}
      <div className="glass-card rounded-2xl p-6">
        <div className="flex items-start gap-4">
          <div className="p-3 bg-purple-500/15 dark:bg-purple-500/20 rounded-lg">
            <Users className="w-8 h-8 text-purple-600 dark:text-purple-400" />
          </div>
          <div>
            <h3 className="text-lg font-semibold text-foreground">AI Investment Committee</h3>
            <p className="text-muted-foreground mt-1">
              Convene a panel of AI analysts to debate your investment decision. Each specialist
              brings a unique perspective: fundamental analysis, technical patterns, risk assessment,
              and market sentiment.
            </p>
            <p className="text-sm text-purple-600 dark:text-purple-400 mt-2 font-medium">
              💰 Cost: 25 credits
            </p>
          </div>
        </div>
      </div>

      {/* ── Action Selection ── */}
      <div>
        <label className="block text-sm font-medium text-foreground mb-2">
          What action do you want the committee to evaluate?
        </label>
        <div className="flex gap-3">
          {(["buy", "sell", "hold"] as const).map((a) => (
            <button
              key={a}
              onClick={() => setAction(a)}
              className={`px-6 py-3 rounded-lg font-medium capitalize transition-colors ${
                action === a
                  ? a === "buy"
                    ? "bg-green-600 text-white"
                    : a === "sell"
                      ? "bg-red-600 text-white"
                      : "bg-yellow-500 text-white"
                  : "bg-muted text-foreground hover:bg-muted/80"
              }`}
            >
              {a}
            </button>
          ))}
        </div>
      </div>

      {/* ── Context Input ── */}
      <div>
        <label className="block text-sm font-medium text-foreground mb-2">
          Additional context (optional)
        </label>
        <textarea
          value={context}
          onChange={(e) => setContext(e.target.value)}
          placeholder="e.g., Planning for 5-year hold, concerned about upcoming earnings..."
          className="w-full p-3 glass-input"
          rows={3}
        />
      </div>

      {/* ── Convene Button ── */}
      <button
        onClick={() => committeeMutation.mutate()}
        disabled={committeeMutation.isPending}
        className="w-full py-4 btn-accent rounded-lg font-semibold disabled:opacity-50 disabled:cursor-not-allowed flex items-center justify-center gap-2"
      >
        {committeeMutation.isPending ? (
          <>
            <ArrowsClockwise size={20} weight="regular" className="animate-spin" />
            Convening Committee...
          </>
        ) : (
          <>
            <Users size={20} weight="regular" />
            Convene AI Committee for {symbol}
          </>
        )}
      </button>

      {/* ── Error State ── */}
      {committeeMutation.isError && (
        <div className="glass-card rounded-xl border border-red-300 dark:border-red-700 p-4">
          <p className="text-red-700 dark:text-red-400">
            <Warning size={16} weight="regular" className="inline-block mr-2" />
            {(committeeMutation.error as ApiError)?.response?.data?.detail ||
              (committeeMutation.error as ApiError)?.message ||
              "Failed to convene committee"}
          </p>
        </div>
      )}

      {/* ── Committee Results ── */}
      {committeeMutation.data && (
        <div className="space-y-6">
          {/* Final Recommendation */}
          <div
            className={`rounded-lg p-6 border-2 ${
              committeeMutation.data.recommendation?.toLowerCase().includes("buy")
                ? "bg-green-500/10 dark:bg-green-500/15 border-green-500"
                : committeeMutation.data.recommendation?.toLowerCase().includes("sell")
                  ? "bg-red-500/10 dark:bg-red-500/15 border-red-500"
                  : "bg-yellow-500/10 dark:bg-yellow-500/15 border-yellow-500"
            }`}
          >
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm text-muted-foreground uppercase tracking-wider">Committee Recommendation</p>
                <h3 className="text-2xl font-bold mt-1 text-foreground">
                  {committeeMutation.data.recommendation}
                </h3>
              </div>
              <div className="text-right">
                <p className="text-sm text-muted-foreground">Confidence</p>
                <p className="text-2xl font-bold text-foreground">
                  {Math.round(
                    (committeeMutation.data.confidence ?? 0) > 1
                      ? (committeeMutation.data.confidence ?? 0)
                      : (committeeMutation.data.confidence ?? 0) * 100,
                  )}
                  %
                </p>
              </div>
            </div>
          </div>

          {/* Agent Opinions */}
          {committeeMutation.data.agent_opinions && (
            <div>
              <h4 className="text-sm font-semibold text-foreground uppercase tracking-wider mb-4">
                Individual Analyst Opinions
              </h4>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4 stagger-in">
                {Object.entries(committeeMutation.data.agent_opinions).map(
                  ([agent, opinion]: [string, AgentOpinion]) => {
                    const agentName =
                      typeof opinion === "object" && opinion?.agent
                        ? opinion.agent
                        : agent.replace(/_/g, " ");
                    const stance = typeof opinion === "object" ? opinion?.stance || "N/A" : "N/A";
                    const confidence = typeof opinion === "object" ? opinion?.confidence : null;
                    const reasoning =
                      typeof opinion === "object"
                        ? opinion?.reasoning ||
                          opinion?.opinion ||
                          opinion?.summary ||
                          opinion?.error ||
                          "No reasoning provided."
                        : String(opinion);
                    const stanceColor = stance.includes("BUY")
                      ? "glass-badge-green"
                      : stance.includes("SELL")
                        ? "glass-badge-red"
                        : "glass-badge-amber";

                    return (
                      <div key={agent} className="glass-card rounded-xl p-4">
                        <div className="flex items-center gap-2 mb-2">
                          <span className="text-lg">
                            {agent.includes("fundamental")
                              ? "📊"
                              : agent.includes("technical")
                                ? "📈"
                                : agent.includes("risk")
                                  ? "🛡️"
                                  : agent.includes("sentiment")
                                    ? "📰"
                                    : "🤖"}
                          </span>
                          <h5 className="font-semibold text-foreground">{agentName}</h5>
                        </div>
                        <div className="flex items-center gap-2 mb-2">
                          <span className={`px-2 py-0.5 rounded text-xs font-semibold ${stanceColor}`}>
                            {stance.replace(/_/g, " ")}
                          </span>
                          {confidence != null && (
                            <span className="text-xs text-muted-foreground">
                              {Math.round(confidence > 1 ? confidence : confidence * 100)}% confidence
                            </span>
                          )}
                        </div>
                        <p className="text-muted-foreground text-sm">{reasoning}</p>
                      </div>
                    );
                  },
                )}
              </div>
            </div>
          )}

          {/* Debate Transcript */}
          {committeeMutation.data.debate && committeeMutation.data.debate.length > 0 && (
            <div>
              <h4 className="text-sm font-semibold text-foreground uppercase tracking-wider mb-4">
                Debate Transcript
              </h4>
              <div className="glass-card rounded-xl p-4 space-y-4 max-h-96 overflow-y-auto">
                {committeeMutation.data.debate.map((entry: DebateEntry | string, i: number) => {
                  const speaker =
                    typeof entry === "string" ? "Analyst" : entry.speaker || entry.agent || "Analyst";
                  const text =
                    typeof entry === "string"
                      ? entry
                      : entry.message || entry.content || JSON.stringify(entry);
                  const borderColor = speaker.toLowerCase().includes("fundamental")
                    ? "border-blue-400"
                    : speaker.toLowerCase().includes("technical")
                      ? "border-indigo-400"
                      : speaker.toLowerCase().includes("risk")
                        ? "border-red-400"
                        : speaker.toLowerCase().includes("sentiment")
                          ? "border-amber-400"
                          : speaker.toLowerCase().includes("director")
                            ? "border-purple-500"
                            : "border-border";
                  const icon = speaker.toLowerCase().includes("fundamental")
                    ? "📊"
                    : speaker.toLowerCase().includes("technical")
                      ? "📈"
                      : speaker.toLowerCase().includes("risk")
                        ? "🛡️"
                        : speaker.toLowerCase().includes("sentiment")
                          ? "📰"
                          : speaker.toLowerCase().includes("director")
                            ? "👔"
                            : "🤖";

                  return (
                    <div key={i} className={`border-l-4 ${borderColor} pl-4`}>
                      <p className="font-semibold text-foreground">
                        {icon} {speaker}
                      </p>
                      <p className="text-muted-foreground mt-1">{text}</p>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {/* Key Factors */}
          {committeeMutation.data.key_factors && committeeMutation.data.key_factors.length > 0 && (
            <div>
              <h4 className="text-sm font-semibold text-foreground uppercase tracking-wider mb-3">
                Key Factors
              </h4>
              <div className="flex flex-wrap gap-2">
                {committeeMutation.data.key_factors.map(
                  (f: string | { emoji?: string; factor: string }, i: number) => {
                    const label = typeof f === "string" ? f : `${f.emoji ?? ""} ${f.factor}`.trim();
                    return (
                      <span key={i} className="glass-badge-purple rounded-full text-sm">
                        {label}
                      </span>
                    );
                  },
                )}
              </div>
            </div>
          )}

          {/* Risks */}
          {committeeMutation.data.risks && committeeMutation.data.risks.length > 0 && (
            <div>
              <h4 className="text-sm font-semibold text-foreground uppercase tracking-wider mb-3">
                Identified Risks
              </h4>
              <div className="space-y-2">
                {committeeMutation.data.risks.map((risk: string, i: number) => (
                  <div key={i} className="flex items-start gap-2 p-3 glass-badge-red rounded-lg">
                    <Warning size={16} weight="regular" className="mt-0.5 flex-shrink-0" />
                    <p className="text-sm">{risk}</p>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Credits Info */}
          <div className="text-center text-sm text-muted-foreground">
            Credits used: {committeeMutation.data.credits_used || 25} | Remaining:{" "}
            {committeeMutation.data.credits_remaining || "N/A"}
          </div>
        </div>
      )}
    </div>
  );
}
