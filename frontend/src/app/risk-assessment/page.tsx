"use client";

import { useCallback, useEffect, useState } from "react";
import { useQuery, useMutation } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import {
  ShieldCheck,
  ArrowRight,
  ArrowLeft,
  CheckCircle,
  CircleNotch,
  ChartPieSlice,
  Scales,
  TrendUp,
  Warning,
} from "@phosphor-icons/react";
import { AuthenticatedLayout } from "@/components/AuthenticatedLayout";
import { AuthGuard } from "@/components/AuthGuard";
import { GlassCard, PageHeader } from "@/components/ui/GlassCard";
import { complianceApi } from "@/lib/api";
import type { RiskQuestion, RiskAssessmentResponse } from "@/types/api";
import { cn } from "@/lib/utils";
import { toast } from "sonner";

// ═════════════════════════════════════════════════════════════════════════════
// Page Component
// ═════════════════════════════════════════════════════════════════════════════

export default function RiskAssessmentPage() {
  return (
    <AuthGuard>
      <RiskAssessmentContent />
    </AuthGuard>
  );
}

// ═════════════════════════════════════════════════════════════════════════════
// Main Content
// ═════════════════════════════════════════════════════════════════════════════

function RiskAssessmentContent() {
  const router = useRouter();
  const [step, setStep] = useState(0); // 0 = intro, 1-5 = questions, 6 = result
  const [answers, setAnswers] = useState<Record<string, number>>({});
  const [result, setResult] = useState<RiskAssessmentResponse | null>(null);

  const { data: questionsData, isLoading } = useQuery({
    queryKey: ["risk-questions"],
    queryFn: complianceApi.getRiskQuestions,
  });

  const submitMutation = useMutation({
    mutationFn: (ans: Record<string, number>) =>
      complianceApi.submitRiskAssessment(ans),
    onSuccess: (data) => {
      setResult(data);
      setStep(questions.length + 1); // go to result step
      toast.success("Risk profile updated!");
    },
    onError: () => {
      toast.error("Failed to submit assessment. Please try again.");
    },
  });

  const questions: RiskQuestion[] = questionsData?.questions ?? [];
  const currentQuestion = questions[step - 1] ?? null;
  const totalQuestions = questions.length;
  const allAnswered = questions.length > 0 && Object.keys(answers).length === questions.length;

  const handleSelect = useCallback(
    (questionId: string, value: number) => {
      setAnswers((prev) => ({ ...prev, [questionId]: value }));
    },
    [],
  );

  const handleNext = useCallback(() => {
    if (step === 0) {
      setStep(1);
    } else if (step <= totalQuestions && currentQuestion) {
      if (answers[currentQuestion.id] === undefined) {
        toast.error("Please select an answer before continuing.");
        return;
      }
      if (step === totalQuestions) {
        // last question — submit
        submitMutation.mutate(answers);
      } else {
        setStep((s) => s + 1);
      }
    }
  }, [step, totalQuestions, currentQuestion, answers, submitMutation]);

  const handleBack = useCallback(() => {
    if (step > 0) setStep((s) => s - 1);
  }, [step]);

  // Keyboard navigation
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if (e.key === "Enter" && step >= 1 && step <= totalQuestions) {
        handleNext();
      }
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [handleNext, step, totalQuestions]);

  if (isLoading) {
    return (
      <AuthenticatedLayout titleKey="Risk Assessment">
        <div className="flex items-center justify-center py-32">
          <CircleNotch size={32} className="animate-spin text-primary" />
        </div>
      </AuthenticatedLayout>
    );
  }

  return (
    <AuthenticatedLayout titleKey="Risk Assessment">
      <div className="mx-auto max-w-2xl">
        {/* Progress bar */}
        {step >= 1 && step <= totalQuestions && (
          <div className="mb-8">
            <div className="flex items-center justify-between mb-2 text-sm text-muted-foreground">
              <span>
                Question {step} of {totalQuestions}
              </span>
              <span>{Math.round((step / totalQuestions) * 100)}%</span>
            </div>
            <div className="h-2 rounded-full bg-muted overflow-hidden">
              <div
                className="h-full rounded-full bg-primary transition-all duration-500"
                style={{ width: `${(step / totalQuestions) * 100}%` }}
              />
            </div>
          </div>
        )}

        {/* ── Step 0: Intro ────────────────────────────────────── */}
        {step === 0 && <IntroStep onStart={handleNext} />}

        {/* ── Steps 1-N: Questions ─────────────────────────────── */}
        {step >= 1 && step <= totalQuestions && currentQuestion && (
          <QuestionStep
            question={currentQuestion}
            selectedValue={answers[currentQuestion.id]}
            onSelect={handleSelect}
            onNext={handleNext}
            onBack={handleBack}
            isLast={step === totalQuestions}
            isSubmitting={submitMutation.isPending}
          />
        )}

        {/* ── Result ───────────────────────────────────────────── */}
        {step > totalQuestions && result && (
          <ResultStep result={result} onDone={() => router.push("/dashboard/")} />
        )}
      </div>
    </AuthenticatedLayout>
  );
}

// ═════════════════════════════════════════════════════════════════════════════
// Intro Step
// ═════════════════════════════════════════════════════════════════════════════

function IntroStep({ onStart }: { onStart: () => void }) {
  return (
    <GlassCard hoverGlow={false} className="p-8 text-center">
      <div className="mx-auto mb-6 flex h-16 w-16 items-center justify-center rounded-2xl bg-primary/10">
        <ShieldCheck size={36} weight="fill" className="text-primary" />
      </div>
      <h1 className="mb-3 text-2xl font-heading font-bold text-foreground">Risk Assessment</h1>
      <p className="mx-auto mb-6 max-w-md text-muted-foreground">
        Answer 5 quick questions to determine your investment risk profile.
        This helps us recommend strategies and allocations tailored to your
        comfort level.
      </p>
      <div className="mb-8 grid grid-cols-1 sm:grid-cols-3 gap-4 text-center stagger-in">
        {[
          { icon: Scales, label: "Personalized Profile" },
          { icon: ChartPieSlice, label: "Smart Allocation" },
          { icon: TrendUp, label: "Better Strategies" },
        ].map(({ icon: Icon, label }) => (
          <GlassCard
            key={label}
            hoverGlow={false}
            className="p-4"
          >
            <Icon size={24} className="mx-auto mb-2 text-primary" />
            <p className="text-xs font-medium text-muted-foreground">{label}</p>
          </GlassCard>
        ))}
      </div>
      <button
        onClick={onStart}
        className="btn-accent inline-flex items-center gap-2 px-6 py-3 text-sm font-semibold"
      >
        Start Assessment
        <ArrowRight size={16} />
      </button>
      <p className="mt-4 text-xs text-muted-foreground">
        Takes about 1 minute. You can retake it anytime.
      </p>
    </GlassCard>
  );
}

// ═════════════════════════════════════════════════════════════════════════════
// Question Step
// ═════════════════════════════════════════════════════════════════════════════

function QuestionStep({
  question,
  selectedValue,
  onSelect,
  onNext,
  onBack,
  isLast,
  isSubmitting,
}: {
  question: RiskQuestion;
  selectedValue: number | undefined;
  onSelect: (questionId: string, value: number) => void;
  onNext: () => void;
  onBack: () => void;
  isLast: boolean;
  isSubmitting: boolean;
}) {
  return (
    <GlassCard hoverGlow={false} className="p-8">
      <h2 className="mb-6 text-lg font-heading font-semibold text-foreground">
        {question.text}
      </h2>
      <div className="mb-8 space-y-3">
        {question.options.map((opt) => {
          const selected = selectedValue === opt.value;
          return (
            <button
              key={opt.value}
              onClick={() => onSelect(question.id, opt.value)}
              className={cn(
                "flex w-full items-center gap-3 rounded-2xl p-4 text-left text-sm transition-all",
                selected
                  ? "glass-card border-primary bg-primary/5 ring-1 ring-primary"
                  : "glass-card hover:border-primary/40",
              )}
            >
              <div
                className={cn(
                  "flex h-6 w-6 shrink-0 items-center justify-center rounded-full border-2 transition-colors",
                  selected
                    ? "border-primary bg-primary"
                    : "border-muted-foreground/30",
                )}
              >
                {selected && (
                  <CheckCircle size={14} weight="fill" className="text-primary-foreground" />
                )}
              </div>
              <span className={cn("text-foreground", selected && "font-medium")}>{opt.label}</span>
            </button>
          );
        })}
      </div>

      {/* Navigation */}
      <div className="flex items-center justify-between">
        <button
          onClick={onBack}
          className="inline-flex items-center gap-1 rounded-2xl px-4 py-2 text-sm text-muted-foreground transition-colors hover:bg-muted"
        >
          <ArrowLeft size={14} />
          Back
        </button>
        <button
          onClick={onNext}
          disabled={selectedValue === undefined || isSubmitting}
          className={cn(
            "inline-flex items-center gap-2 rounded-2xl px-6 py-3 text-sm font-semibold transition-colors",
            selectedValue !== undefined
              ? "btn-accent"
              : "cursor-not-allowed bg-muted text-muted-foreground",
          )}
        >
          {isSubmitting ? (
            <>
              <CircleNotch size={16} className="animate-spin" />
              Submitting...
            </>
          ) : isLast ? (
            <>
              Submit
              <CheckCircle size={16} />
            </>
          ) : (
            <>
              Next
              <ArrowRight size={16} />
            </>
          )}
        </button>
      </div>
    </GlassCard>
  );
}

// ═════════════════════════════════════════════════════════════════════════════
// Result Step
// ═════════════════════════════════════════════════════════════════════════════

const LEVEL_CONFIG: Record<string, { color: string; bgColor: string; badge: string; label: string }> = {
  conservative: {
    color: "text-blue-600 dark:text-blue-400",
    bgColor: "bg-blue-500/10",
    badge: "glass-badge-purple",
    label: "Conservative",
  },
  moderate: {
    color: "text-amber-600 dark:text-amber-400",
    bgColor: "bg-amber-500/10",
    badge: "glass-badge-amber",
    label: "Moderate",
  },
  aggressive: {
    color: "text-red-600 dark:text-red-400",
    bgColor: "bg-red-500/10",
    badge: "glass-badge-red",
    label: "Aggressive",
  },
};

const ALLOC_COLORS: Record<string, string> = {
  stocks: "bg-emerald-500",
  bonds: "bg-blue-500",
  alternatives: "bg-purple-500",
  cash: "bg-gray-400",
};

function ResultStep({
  result,
  onDone,
}: {
  result: RiskAssessmentResponse;
  onDone: () => void;
}) {
  const cfg = LEVEL_CONFIG[result.risk_level] ?? LEVEL_CONFIG.moderate ?? {
    color: "text-yellow-600 dark:text-yellow-400",
    bgColor: "bg-yellow-500/10",
    badge: "glass-badge-amber",
    label: "Moderate",
  };
  const alloc = result.recommended_allocation;

  return (
    <div className="space-y-6 stagger-in">
      {/* Score card */}
      <GlassCard hoverGlow={false} className="p-8 text-center">
        <div
          className={cn(
            "mx-auto mb-4 flex h-20 w-20 items-center justify-center rounded-full",
            cfg.bgColor,
          )}
        >
          <span className={cn("text-3xl font-bold", cfg.color)}>
            {result.risk_score}
          </span>
        </div>
        <h2 className="mb-1 text-xl font-heading font-bold text-foreground">
          Your Risk Profile:{" "}
          <span className={cfg.badge + " text-sm"}>{cfg.label}</span>
        </h2>
        <p className="mx-auto max-w-md text-sm text-muted-foreground">
          {result.profile_description}
        </p>
      </GlassCard>

      {/* Recommended allocation */}
      <GlassCard hoverGlow={false} className="p-6">
        <h3 className="mb-4 text-sm font-semibold uppercase tracking-wider text-muted-foreground">
          Recommended Allocation
        </h3>

        {/* Visual bar */}
        <div className="mb-4 flex h-6 overflow-hidden rounded-full">
          {Object.entries(alloc).map(([key, pct]) =>
            pct > 0 ? (
              <div
                key={key}
                className={cn("transition-all", ALLOC_COLORS[key] ?? "bg-gray-300")}
                style={{ width: `${pct}%` }}
                title={`${key}: ${pct}%`}
              />
            ) : null,
          )}
        </div>

        {/* Legend */}
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {Object.entries(alloc).map(([key, pct]) => (
            <div key={key} className="flex items-center gap-2">
              <div
                className={cn(
                  "h-3 w-3 rounded-full",
                  ALLOC_COLORS[key] ?? "bg-gray-300",
                )}
              />
              <span className="text-sm capitalize text-foreground">{key}</span>
              <span className="ml-auto text-sm font-semibold text-foreground">{pct}%</span>
            </div>
          ))}
        </div>
      </GlassCard>

      {/* Info box */}
      <GlassCard hoverGlow={false} className="flex gap-3 p-4 border-amber-500/30">
        <Warning size={20} className="mt-0.5 shrink-0 text-amber-500" />
        <p className="text-sm text-muted-foreground">
          This is a general recommendation based on your risk tolerance.
          Actual portfolio allocation may vary depending on market conditions
          and your specific financial goals. You can retake this assessment
          at any time from Settings.
        </p>
      </GlassCard>

      {/* CTA */}
      <div className="flex justify-center">
        <button
          onClick={onDone}
          className="btn-accent inline-flex items-center gap-2 px-8 py-3 text-sm font-semibold"
        >
          Go to Dashboard
          <ArrowRight size={16} />
        </button>
      </div>
    </div>
  );
}
