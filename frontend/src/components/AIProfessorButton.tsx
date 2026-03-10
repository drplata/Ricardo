"use client";

import { useState, useCallback } from "react";
import { useMutation } from "@tanstack/react-query";
import { analysisApi } from "@/lib/api";
import { Info, X, Sparkle, BookOpen, Lightbulb, ArrowsClockwise, Database, Lightning } from "@phosphor-icons/react";
import { useModalAccessibility } from "@/hooks/useModalAccessibility";

interface ApiError {
  response?: {
    status?: number;
    data?: { detail?: string };
  };
  message?: string;
}

interface AIProfessorButtonProps {
  concept: string;
  context?: string;
  className?: string;
  size?: "sm" | "md" | "lg";
}

export function AIProfessorButton({ 
  concept, 
  context, 
  className = "",
  size = "sm"
}: AIProfessorButtonProps) {
  const [isOpen, setIsOpen] = useState(false);
  const closeModal = useCallback(() => setIsOpen(false), []);
  const modalRef = useModalAccessibility(isOpen, closeModal);

  const explainMutation = useMutation({
    mutationFn: (refresh: boolean = false) => analysisApi.explain(concept, context, refresh),
  });

  const handleClick = (e: React.MouseEvent) => {
    e.stopPropagation();
    e.preventDefault();
    setIsOpen(true);
    if (!explainMutation.data && !explainMutation.isPending) {
      explainMutation.mutate(false);
    }
  };

  const handleRefresh = (e: React.MouseEvent) => {
    e.stopPropagation();
    e.preventDefault();
    explainMutation.mutate(true);
  };

  const sizeClasses = {
    sm: 16,
    md: 20,
    lg: 24
  };

  return (
    <>
      {/* Info Button */}
      <button
        onClick={handleClick}
        className={`inline-flex items-center justify-center p-1 rounded-full 
          text-purple-500 hover:text-purple-700 hover:bg-purple-50 
          transition-colors focus:outline-none focus:ring-2 focus:ring-purple-300 
          ${className}`}
        title={`Learn about ${concept}`}
        aria-label={`Get AI explanation for ${concept}`}
      >
        <Info size={sizeClasses[size]} />
      </button>

      {/* Modal Overlay */}
      {isOpen && (
        <div 
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
          onClick={() => setIsOpen(false)}
        >
          <div 
            ref={modalRef}
            role="dialog"
            aria-modal="true"
            aria-label={`AI Professor: ${concept}`}
            className="bg-background rounded-2xl shadow-card-elevated max-w-lg w-full max-h-[80vh] overflow-hidden"
            onClick={(e) => e.stopPropagation()}
          >
            {/* Header */}
            <div className="bg-gradient-to-r from-purple-600 to-indigo-600 px-6 py-4 flex items-center justify-between">
              <div className="flex items-center gap-3">
                <div className="p-2 bg-white/20 rounded-lg">
                  <BookOpen size={20} weight="fill" className="text-white" />
                </div>
                <div>
                  <h3 className="text-white font-semibold">AI Professor</h3>
                  <p className="text-purple-200 text-sm">{concept}</p>
                </div>
              </div>
              <button
                onClick={() => setIsOpen(false)}
                className="p-1 hover:bg-white/20 rounded-lg transition-colors"
              >
                <X size={20} weight="bold" className="text-white" />
              </button>
            </div>

            {/* Content */}
            <div className="p-6 overflow-y-auto max-h-[60vh]">
              {explainMutation.isPending && (
                <div className="flex flex-col items-center justify-center py-8">
                  <ArrowsClockwise size={40} weight="bold" className="text-purple-500 animate-spin mb-4" />
                  <p className="text-muted-foreground">Generating explanation...</p>
                </div>
              )}

              {explainMutation.isError && (
                <div className="text-center py-8">
                  <div className="text-red-100 bg-red-500 rounded-full w-12 h-12 flex items-center justify-center mx-auto mb-4">
                    <X size={24} weight="bold" />
                  </div>
                  <p className="text-red-600 dark:text-red-400 mb-2 font-medium">
                    Failed to generate explanation
                  </p>
                  <p className="text-muted-foreground text-sm mb-4">
                    {(explainMutation.error as ApiError)?.response?.data?.detail || 
                     (explainMutation.error as ApiError)?.message ||
                     "Unable to connect to AI service"}
                  </p>
                  <button
                    onClick={handleRefresh}
                    className="px-4 py-2 bg-purple-600 text-white rounded-lg hover:bg-purple-700 inline-flex items-center gap-2"
                  >
                    <ArrowsClockwise size={16} />
                    Try Again
                  </button>
                </div>
              )}

              {explainMutation.data && (
                <div className="space-y-6">
                  {/* Simple Explanation */}
                  {explainMutation.data.simple_explanation && (
                    <div className="bg-gradient-to-r from-yellow-50 to-amber-50 dark:from-yellow-950/30 dark:to-amber-950/30 rounded-lg p-4 border border-yellow-200 dark:border-yellow-800">
                      <div className="flex items-center gap-2 mb-2">
                        <Lightbulb size={20} weight="fill" className="text-yellow-600 dark:text-yellow-400" />
                        <span className="font-semibold text-yellow-800 dark:text-yellow-300">In Simple Terms</span>
                      </div>
                      <p className="text-yellow-900 dark:text-yellow-200">{explainMutation.data.simple_explanation}</p>
                    </div>
                  )}

                  {/* Detailed Explanation */}
                  <div>
                    <div className="flex items-center gap-2 mb-3">
                      <Sparkle size={20} weight="fill" className="text-purple-600 dark:text-purple-400" />
                      <span className="font-semibold text-foreground">Detailed Explanation</span>
                    </div>
                    <div className="text-muted-foreground space-y-3 leading-relaxed">
                      {(explainMutation.data.explanation ?? "").split('\n\n').map((paragraph: string, i: number) => (
                        <p key={i}>{paragraph}</p>
                      ))}
                    </div>
                  </div>

                  {/* Category Badge */}
                  {explainMutation.data.category && (
                    <div className="flex items-center gap-2 pt-2">
                      <span className="text-sm text-muted-foreground">Category:</span>
                      <span className="px-2 py-1 bg-purple-100 dark:bg-purple-900/40 text-purple-700 dark:text-purple-300 text-sm rounded-full capitalize">
                        {explainMutation.data.category}
                      </span>
                    </div>
                  )}

                  {/* Cache Info & Refresh */}
                  <div className="flex items-center justify-between border-t pt-3 mt-4">
                    <div className="text-xs text-muted-foreground">
                      {explainMutation.data.from_cache ? (
                        <span className="inline-flex items-center gap-1">
                          <Database size={12} />
                          Retrieved from cache (no credits used)
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1">
                          <Lightning size={12} weight="fill" />
                          {explainMutation.data.ai_source === "grok" ? "Generated with Grok" : "Generated with Claude"}
                          {explainMutation.data.credits_used > 0 && ` • ${explainMutation.data.credits_used} credits`}
                        </span>
                      )}
                    </div>
                    <button
                      onClick={handleRefresh}
                      disabled={explainMutation.isPending}
                      className="text-xs text-purple-600 hover:text-purple-800 inline-flex items-center gap-1 disabled:opacity-50"
                      title="Regenerate explanation"
                    >
                      <ArrowsClockwise size={12} className={explainMutation.isPending ? 'animate-spin' : ''} />
                      Refresh
                    </button>
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </>
  );
}

// Helper component for inline usage with text
export function ConceptWithExplanation({ 
  children, 
  concept, 
  context 
}: { 
  children: React.ReactNode; 
  concept: string; 
  context?: string;
}) {
  return (
    <span className="inline-flex items-center gap-1">
      {children}
      <AIProfessorButton concept={concept} context={context} size="sm" />
    </span>
  );
}
