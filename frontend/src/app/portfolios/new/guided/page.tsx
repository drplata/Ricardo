"use client";

import { useState, useMemo, useCallback } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  ArrowRight,
  Check,
  CircleNotch,
  ShieldCheck,
  Target,
  CurrencyDollar,
  Sliders,
  Strategy,
  Leaf,
  CheckCircle,
  ChartLineUp,
  ChartBar,
  Coins,
  GraduationCap,
  Scales,
  PiggyBank,
} from "@phosphor-icons/react";
import { portfolioApi, strategyApi, useAuthStore } from "@/lib/api";
import { cn, formatCurrency } from "@/lib/utils";
import { AuthGuard } from "@/components/AuthGuard";
import { PageHeader, SectionHeader } from "@/components/ui/GlassCard";
import { useI18n } from "@/lib/i18n";
import { toast } from "sonner";
import type {
  InvestmentGoalType,
  ExperienceLevel,
  GuidedPortfolioPayload,
  GuidedPortfolioResponse,
} from "@/types/api";

// ── Constants ─────────────────────────────────────────────────────────────

const STEPS = ["risk", "goals", "capital", "preferences", "strategy"] as const;
type WizardStep = (typeof STEPS)[number];

const SECTOR_OPTIONS = [
  "Technology",
  "Healthcare",
  "Financial Services",
  "Consumer Cyclical",
  "Industrials",
  "Communication Services",
  "Consumer Defensive",
  "Energy",
  "Utilities",
  "Real Estate",
  "Basic Materials",
];

const GOAL_OPTIONS: {
  value: InvestmentGoalType;
  icon: React.ElementType;
  labelKey: string;
  descKey: string;
}[] = [
  {
    value: "growth",
    icon: ChartLineUp,
    labelKey: "guided_wizard.goal_growth",
    descKey: "guided_wizard.goal_growth_desc",
  },
  {
    value: "income",
    icon: Coins,
    labelKey: "guided_wizard.goal_income",
    descKey: "guided_wizard.goal_income_desc",
  },
  {
    value: "preservation",
    icon: ShieldCheck,
    labelKey: "guided_wizard.goal_preservation",
    descKey: "guided_wizard.goal_preservation_desc",
  },
  {
    value: "balanced",
    icon: Scales,
    labelKey: "guided_wizard.goal_balanced",
    descKey: "guided_wizard.goal_balanced_desc",
  },
  {
    value: "retirement",
    icon: PiggyBank,
    labelKey: "guided_wizard.goal_retirement",
    descKey: "guided_wizard.goal_retirement_desc",
  },
  {
    value: "education",
    icon: GraduationCap,
    labelKey: "guided_wizard.goal_education",
    descKey: "guided_wizard.goal_education_desc",
  },
];

// Risk questionnaire: each answer maps to a risk score contribution (1-4)
interface RiskQuestion {
  questionKey: string;
  answers: { labelKey: string; score: number }[];
}

const RISK_QUESTIONS: RiskQuestion[] = [
  {
    questionKey: "guided_wizard.risk_question_1",
    answers: [
      { labelKey: "guided_wizard.risk_answer_1a", score: 1 },
      { labelKey: "guided_wizard.risk_answer_1b", score: 2 },
      { labelKey: "guided_wizard.risk_answer_1c", score: 3 },
      { labelKey: "guided_wizard.risk_answer_1d", score: 4 },
    ],
  },
  {
    questionKey: "guided_wizard.risk_question_2",
    answers: [
      { labelKey: "guided_wizard.risk_answer_2a", score: 1 },
      { labelKey: "guided_wizard.risk_answer_2b", score: 2 },
      { labelKey: "guided_wizard.risk_answer_2c", score: 3 },
      { labelKey: "guided_wizard.risk_answer_2d", score: 4 },
    ],
  },
  {
    questionKey: "guided_wizard.risk_question_3",
    answers: [
      { labelKey: "guided_wizard.risk_answer_3a", score: 1 },
      { labelKey: "guided_wizard.risk_answer_3b", score: 2 },
      { labelKey: "guided_wizard.risk_answer_3c", score: 3 },
      { labelKey: "guided_wizard.risk_answer_3d", score: 4 },
    ],
  },
  {
    questionKey: "guided_wizard.risk_question_4",
    answers: [
      { labelKey: "guided_wizard.risk_answer_4a", score: 4 },
      { labelKey: "guided_wizard.risk_answer_4b", score: 3 },
      { labelKey: "guided_wizard.risk_answer_4c", score: 2 },
      { labelKey: "guided_wizard.risk_answer_4d", score: 1 },
    ],
  },
  {
    questionKey: "guided_wizard.risk_question_5",
    answers: [
      { labelKey: "guided_wizard.risk_answer_5a", score: 1 },
      { labelKey: "guided_wizard.risk_answer_5b", score: 2 },
      { labelKey: "guided_wizard.risk_answer_5c", score: 3 },
      { labelKey: "guided_wizard.risk_answer_5d", score: 4 },
    ],
  },
];

// ── Page Entry ────────────────────────────────────────────────────────────

export default function GuidedPortfolioPage() {
  return (
    <AuthGuard>
      <GuidedWizardContent />
    </AuthGuard>
  );
}

// ── Wizard Content ────────────────────────────────────────────────────────

function GuidedWizardContent() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const { isAuthenticated } = useAuthStore();
  const { t } = useI18n();

  // Wizard navigation
  const [currentStep, setCurrentStep] = useState<WizardStep>("risk");
  const stepIndex = STEPS.indexOf(currentStep);

  // Step 1: Risk profile
  const [riskAnswers, setRiskAnswers] = useState<(number | null)[]>(
    Array(RISK_QUESTIONS.length).fill(null),
  );

  // Step 2: Investment goal
  const [investmentGoal, setInvestmentGoal] = useState<InvestmentGoalType | null>(null);

  // Step 3: Capital & timeline
  const [capital, setCapital] = useState("");
  const [timeHorizon, setTimeHorizon] = useState(5);
  const [portfolioName, setPortfolioName] = useState("");
  const [maxPositions, setMaxPositions] = useState(10);

  // Step 4: Preferences
  const [preferredSectors, setPreferredSectors] = useState<string[]>([]);
  const [excludedSectors, setExcludedSectors] = useState<string[]>([]);
  const [esgOnly, setEsgOnly] = useState(false);
  const [experienceLevel, setExperienceLevel] = useState<ExperienceLevel>("intermediate");

  // Step 5: Strategy selection
  const [selectedStrategyId, setSelectedStrategyId] = useState<number | null>(null);

  // Success state
  const [result, setResult] = useState<GuidedPortfolioResponse | null>(null);

  // ─── Computed risk score (1-10 scale) ────────────────────────────────
  const riskScore = useMemo(() => {
    const answered = riskAnswers.filter((a) => a !== null) as number[];
    if (answered.length === 0) return 0;
    const total = answered.reduce((sum, v) => sum + v, 0);
    const maxTotal = answered.length * 4;
    // Map from [answered.length..maxTotal] to [1..10]
    return Math.max(1, Math.min(10, Math.round((total / maxTotal) * 10)));
  }, [riskAnswers]);

  const allRiskAnswered = riskAnswers.every((a) => a !== null);

  // ─── Risk level label ────────────────────────────────────────────────
  const riskLabel = useMemo(() => {
    if (riskScore <= 3) return t("guided_wizard.risk_conservative");
    if (riskScore <= 6) return t("guided_wizard.risk_moderate");
    return t("guided_wizard.risk_aggressive");
  }, [riskScore, t]);

  // ─── Risk level for strategy recommendations ────────────────────────
  const riskLevelParam = useMemo(() => {
    if (riskScore <= 3) return "conservative";
    if (riskScore <= 6) return "moderate";
    return "aggressive";
  }, [riskScore]);

  // ─── Strategy recommendations ────────────────────────────────────────
  const recommendationsQuery = useQuery({
    queryKey: [
      "strategy-recommendations",
      riskLevelParam,
      investmentGoal,
      capital,
      timeHorizon,
    ],
    queryFn: () =>
      strategyApi.recommendations({
        principal: parseFloat(capital) || 10000,
        time_horizon:
          timeHorizon <= 2
            ? "short"
            : timeHorizon <= 7
              ? "medium"
              : "long",
        risk_level: riskLevelParam,
        investment_goal: investmentGoal || "growth",
      }),
    enabled:
      isAuthenticated &&
      currentStep === "strategy" &&
      allRiskAnswered &&
      !!investmentGoal &&
      parseFloat(capital) > 0,
    staleTime: 5 * 60_000,
  });

  const recommendations = recommendationsQuery.data?.recommendations ?? [];

  // ─── Create mutation ─────────────────────────────────────────────────
  const createMutation = useMutation({
    mutationFn: (payload: GuidedPortfolioPayload) =>
      portfolioApi.guidedCreate(payload),
    onSuccess: (data) => {
      queryClient.invalidateQueries({ queryKey: ["portfolios"] });
      setResult(data);
      toast.success(
        `${t("guided_wizard.success_title")} ${data.positions_created} ${t("guided_wizard.success_positions")}`,
      );
    },
    onError: (error: unknown) => {
      const message =
        error instanceof Error
          ? error.message
          : "Failed to create portfolio";
      toast.error(message);
    },
  });

  // ─── Step validation ─────────────────────────────────────────────────
  const canAdvance = useCallback((): boolean => {
    switch (currentStep) {
      case "risk":
        return allRiskAnswered;
      case "goals":
        return !!investmentGoal;
      case "capital":
        return parseFloat(capital) >= 100;
      case "preferences":
        return true; // Preferences are all optional
      case "strategy":
        return selectedStrategyId !== null;
      default:
        return false;
    }
  }, [currentStep, allRiskAnswered, investmentGoal, capital, selectedStrategyId]);

  // ─── Navigation ──────────────────────────────────────────────────────
  const goNext = useCallback(() => {
    const next = STEPS[stepIndex + 1];
    if (stepIndex < STEPS.length - 1 && next) {
      setCurrentStep(next);
    }
  }, [stepIndex]);

  const goPrev = useCallback(() => {
    const prev = STEPS[stepIndex - 1];
    if (stepIndex > 0 && prev) {
      setCurrentStep(prev);
    }
  }, [stepIndex]);

  // ─── Submit ──────────────────────────────────────────────────────────
  const handleSubmit = useCallback(() => {
    if (!selectedStrategyId || !investmentGoal) return;

    const payload: GuidedPortfolioPayload = {
      risk_score: riskScore,
      investment_goal: investmentGoal,
      capital: parseFloat(capital),
      time_horizon_years: timeHorizon,
      preferred_sectors: preferredSectors,
      excluded_sectors: excludedSectors,
      esg_only: esgOnly,
      experience_level: experienceLevel,
      strategy_id: selectedStrategyId,
      portfolio_name: portfolioName.trim() || "My Portfolio",
      max_positions: maxPositions,
    };

    createMutation.mutate(payload);
  }, [
    selectedStrategyId,
    investmentGoal,
    riskScore,
    capital,
    timeHorizon,
    preferredSectors,
    excludedSectors,
    esgOnly,
    experienceLevel,
    portfolioName,
    maxPositions,
    createMutation,
  ]);

  // ─── Sector toggle helper ───────────────────────────────────────────
  const toggleSector = (
    sector: string,
    list: string[],
    setList: React.Dispatch<React.SetStateAction<string[]>>,
    otherList: string[],
    setOtherList: React.Dispatch<React.SetStateAction<string[]>>,
  ) => {
    if (list.includes(sector)) {
      setList(list.filter((s) => s !== sector));
    } else {
      setList([...list, sector]);
      // Remove from opposite list if present
      if (otherList.includes(sector)) {
        setOtherList(otherList.filter((s) => s !== sector));
      }
    }
  };

  // ─── Success View ────────────────────────────────────────────────────
  if (result) {
    return (
      <div className="min-h-screen bg-background p-6">
        <div className="max-w-2xl mx-auto text-center space-y-8 pt-20">
          <div className="inline-flex items-center justify-center w-20 h-20 rounded-full bg-emerald-500/20">
            <CheckCircle className="h-10 w-10 text-emerald-400" weight="fill" />
          </div>
          <h1 className="text-3xl font-bold">{t("guided_wizard.success_title")}</h1>
          <p className="text-lg text-muted-foreground">
            <span className="font-semibold text-foreground">{result.portfolio_name}</span>
            {" — "}
            {result.positions_created} {t("guided_wizard.success_positions")}
          </p>
          <div className="glass-card rounded-2xl p-6 text-left">
            <div className="grid grid-cols-2 gap-4 text-sm">
              <div>
                <span className="text-muted-foreground">Strategy</span>
                <p className="font-medium">{result.strategy_name}</p>
              </div>
              <div>
                <span className="text-muted-foreground">Capital</span>
                <p className="font-medium">{formatCurrency(result.capital)}</p>
              </div>
              <div className="col-span-2">
                <span className="text-muted-foreground">Allocation</span>
                <div className="flex flex-wrap gap-2 mt-1">
                  {Object.entries(result.target_allocation).map(([ticker, weight]) => (
                    <span
                      key={ticker}
                      className="px-2 py-0.5 rounded-full text-xs font-mono bg-primary/10 text-primary"
                    >
                      {ticker}: {(weight * 100).toFixed(1)}%
                    </span>
                  ))}
                </div>
              </div>
            </div>
          </div>
          <div className="flex justify-center gap-4">
            <Link
              href={`/portfolios`}
              className="btn-outline px-6 py-2.5 rounded-xl"
            >
              {t("guided_wizard.back_to_portfolios")}
            </Link>
            <Link
              href={`/portfolios`}
              className="btn-primary px-6 py-2.5 rounded-xl"
            >
              {t("guided_wizard.view_portfolio")}
            </Link>
          </div>
        </div>
      </div>
    );
  }

  // ─── Step Icons for Stepper ──────────────────────────────────────────
  const stepIcons: Record<WizardStep, React.ElementType> = {
    risk: ShieldCheck,
    goals: Target,
    capital: CurrencyDollar,
    preferences: Sliders,
    strategy: Strategy,
  };

  const stepLabels: Record<WizardStep, string> = {
    risk: t("guided_wizard.step_risk"),
    goals: t("guided_wizard.step_goals"),
    capital: t("guided_wizard.step_capital"),
    preferences: t("guided_wizard.step_preferences"),
    strategy: t("guided_wizard.step_strategy"),
  };

  // ─── Render ──────────────────────────────────────────────────────────
  return (
    <div className="min-h-screen bg-background p-6">
      <div className="max-w-3xl mx-auto">
        {/* Header */}
        <div className="flex items-center space-x-4 mb-6">
          <Link
            href="/portfolios/new"
            className="btn-outline p-2"
            aria-label="Back"
          >
            <ArrowLeft className="h-5 w-5" />
          </Link>
          <PageHeader
            title={t("guided_wizard.title")}
            subtitle={t("guided_wizard.subtitle")}
          />
        </div>

        {/* Stepper */}
        <div className="flex items-center justify-between mb-8" role="navigation" aria-label="Wizard steps">
          {STEPS.map((step, i) => {
            const Icon = stepIcons[step];
            const isActive = i === stepIndex;
            const isComplete = i < stepIndex;
            return (
              <div key={step} className="flex items-center flex-1 last:flex-none">
                <button
                  onClick={() => i <= stepIndex && setCurrentStep(step)}
                  disabled={i > stepIndex}
                  className={cn(
                    "flex flex-col items-center gap-1 transition-all",
                    isActive && "scale-105",
                    i > stepIndex && "opacity-40 cursor-not-allowed",
                  )}
                  aria-current={isActive ? "step" : undefined}
                >
                  <div
                    className={cn(
                      "w-10 h-10 rounded-full flex items-center justify-center transition-colors",
                      isComplete && "bg-emerald-500/20 text-emerald-400",
                      isActive && "bg-primary/20 text-primary ring-2 ring-primary/40",
                      !isComplete && !isActive && "bg-muted/50 text-muted-foreground",
                    )}
                  >
                    {isComplete ? (
                      <Check className="h-5 w-5" weight="bold" />
                    ) : (
                      <Icon className="h-5 w-5" />
                    )}
                  </div>
                  <span
                    className={cn(
                      "text-xs font-medium hidden sm:block",
                      isActive ? "text-primary" : "text-muted-foreground",
                    )}
                  >
                    {stepLabels[step]}
                  </span>
                </button>
                {i < STEPS.length - 1 && (
                  <div
                    className={cn(
                      "flex-1 h-px mx-2",
                      i < stepIndex ? "bg-emerald-500/40" : "bg-border",
                    )}
                  />
                )}
              </div>
            );
          })}
        </div>

        {/* Step Content */}
        <div className="glass-card rounded-2xl p-6 mb-6 stagger-in">
          {currentStep === "risk" && (
            <RiskStep
              t={t}
              answers={riskAnswers}
              setAnswers={setRiskAnswers}
              riskScore={riskScore}
              riskLabel={riskLabel}
            />
          )}

          {currentStep === "goals" && (
            <GoalStep
              t={t}
              selected={investmentGoal}
              onSelect={setInvestmentGoal}
            />
          )}

          {currentStep === "capital" && (
            <CapitalStep
              t={t}
              capital={capital}
              setCapital={setCapital}
              timeHorizon={timeHorizon}
              setTimeHorizon={setTimeHorizon}
              portfolioName={portfolioName}
              setPortfolioName={setPortfolioName}
              maxPositions={maxPositions}
              setMaxPositions={setMaxPositions}
            />
          )}

          {currentStep === "preferences" && (
            <PreferencesStep
              t={t}
              preferredSectors={preferredSectors}
              excludedSectors={excludedSectors}
              esgOnly={esgOnly}
              experienceLevel={experienceLevel}
              onTogglePreferred={(s) =>
                toggleSector(s, preferredSectors, setPreferredSectors, excludedSectors, setExcludedSectors)
              }
              onToggleExcluded={(s) =>
                toggleSector(s, excludedSectors, setExcludedSectors, preferredSectors, setPreferredSectors)
              }
              onEsgChange={setEsgOnly}
              onExperienceChange={setExperienceLevel}
            />
          )}

          {currentStep === "strategy" && (
            <StrategyStep
              t={t}
              recommendations={recommendations}
              isLoading={recommendationsQuery.isLoading}
              selectedId={selectedStrategyId}
              onSelect={setSelectedStrategyId}
              onRefetch={() => recommendationsQuery.refetch()}
            />
          )}
        </div>

        {/* Navigation Buttons */}
        <div className="flex justify-between">
          <button
            onClick={goPrev}
            disabled={stepIndex === 0}
            className={cn(
              "btn-outline px-5 py-2.5 rounded-xl flex items-center gap-2",
              stepIndex === 0 && "invisible",
            )}
          >
            <ArrowLeft className="h-4 w-4" />
            {t("common.previous")}
          </button>

          {currentStep === "strategy" ? (
            <button
              onClick={handleSubmit}
              disabled={!canAdvance() || createMutation.isPending}
              className="btn-primary px-6 py-2.5 rounded-xl flex items-center gap-2 disabled:opacity-50"
            >
              {createMutation.isPending ? (
                <>
                  <CircleNotch className="h-4 w-4 animate-spin" />
                  {t("guided_wizard.creating")}
                </>
              ) : (
                <>
                  {t("guided_wizard.create_portfolio")}
                  <Check className="h-4 w-4" weight="bold" />
                </>
              )}
            </button>
          ) : (
            <button
              onClick={goNext}
              disabled={!canAdvance()}
              className="btn-primary px-5 py-2.5 rounded-xl flex items-center gap-2 disabled:opacity-50"
            >
              {t("common.next")}
              <ArrowRight className="h-4 w-4" />
            </button>
          )}
        </div>
      </div>
    </div>
  );
}

// ── Step 1: Risk Profile ──────────────────────────────────────────────────

function RiskStep({
  t,
  answers,
  setAnswers,
  riskScore,
  riskLabel,
}: {
  t: (key: string) => string;
  answers: (number | null)[];
  setAnswers: React.Dispatch<React.SetStateAction<(number | null)[]>>;
  riskScore: number;
  riskLabel: string;
}) {
  return (
    <div className="space-y-6">
      <SectionHeader title={t("guided_wizard.step_risk")} />

      {RISK_QUESTIONS.map((q, qi) => (
        <div key={qi} className="space-y-2">
          <p className="text-sm font-medium">
            {qi + 1}. {t(q.questionKey)}
          </p>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
            {q.answers.map((a, ai) => {
              const isSelected = answers[qi] === a.score;
              return (
                <button
                  key={ai}
                  onClick={() =>
                    setAnswers((prev) => {
                      const next = [...prev];
                      next[qi] = a.score;
                      return next;
                    })
                  }
                  className={cn(
                    "text-left px-4 py-2.5 rounded-xl text-sm transition-all border",
                    isSelected
                      ? "border-primary bg-primary/10 text-primary font-medium"
                      : "border-border hover:border-primary/40 text-muted-foreground hover:text-foreground",
                  )}
                >
                  {t(a.labelKey)}
                </button>
              );
            })}
          </div>
        </div>
      ))}

      {/* Risk Score Display */}
      {answers.some((a) => a !== null) && (
        <div className="mt-6 p-4 rounded-xl bg-muted/30 border border-border">
          <p className="text-sm text-muted-foreground mb-2">
            {t("guided_wizard.your_risk_score")}
          </p>
          <div className="flex items-center gap-4">
            <div className="flex-1 h-3 rounded-full bg-muted overflow-hidden">
              <div
                className={cn(
                  "h-full rounded-full transition-all duration-500",
                  riskScore <= 3 && "bg-blue-500",
                  riskScore > 3 && riskScore <= 6 && "bg-amber-500",
                  riskScore > 6 && "bg-red-500",
                )}
                style={{ width: `${(riskScore / 10) * 100}%` }}
              />
            </div>
            <span className="text-lg font-bold min-w-[3ch] text-right">
              {riskScore}/10
            </span>
            <span
              className={cn(
                "text-sm font-medium px-2 py-0.5 rounded-full",
                riskScore <= 3 && "bg-blue-500/10 text-blue-400",
                riskScore > 3 && riskScore <= 6 && "bg-amber-500/10 text-amber-400",
                riskScore > 6 && "bg-red-500/10 text-red-400",
              )}
            >
              {riskLabel}
            </span>
          </div>
        </div>
      )}
    </div>
  );
}

// ── Step 2: Investment Goals ──────────────────────────────────────────────

function GoalStep({
  t,
  selected,
  onSelect,
}: {
  t: (key: string) => string;
  selected: InvestmentGoalType | null;
  onSelect: (goal: InvestmentGoalType) => void;
}) {
  return (
    <div className="space-y-4">
      <SectionHeader title={t("guided_wizard.step_goals")} />
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        {GOAL_OPTIONS.map((goal) => {
          const Icon = goal.icon;
          const isSelected = selected === goal.value;
          return (
            <button
              key={goal.value}
              onClick={() => onSelect(goal.value)}
              className={cn(
                "flex items-start gap-3 p-4 rounded-xl border text-left transition-all",
                isSelected
                  ? "border-primary bg-primary/10 ring-1 ring-primary/30"
                  : "border-border hover:border-primary/40",
              )}
            >
              <div
                className={cn(
                  "w-10 h-10 rounded-lg flex items-center justify-center shrink-0",
                  isSelected ? "bg-primary/20 text-primary" : "bg-muted/50 text-muted-foreground",
                )}
              >
                <Icon className="h-5 w-5" />
              </div>
              <div>
                <p className={cn("font-medium text-sm", isSelected && "text-primary")}>
                  {t(goal.labelKey)}
                </p>
                <p className="text-xs text-muted-foreground mt-0.5">
                  {t(goal.descKey)}
                </p>
              </div>
            </button>
          );
        })}
      </div>
    </div>
  );
}

// ── Step 3: Capital & Timeline ────────────────────────────────────────────

function CapitalStep({
  t,
  capital,
  setCapital,
  timeHorizon,
  setTimeHorizon,
  portfolioName,
  setPortfolioName,
  maxPositions,
  setMaxPositions,
}: {
  t: (key: string) => string;
  capital: string;
  setCapital: (v: string) => void;
  timeHorizon: number;
  setTimeHorizon: (v: number) => void;
  portfolioName: string;
  setPortfolioName: (v: string) => void;
  maxPositions: number;
  setMaxPositions: (v: number) => void;
}) {
  return (
    <div className="space-y-5">
      <SectionHeader title={t("guided_wizard.step_capital")} />

      {/* Portfolio Name */}
      <div>
        <label className="block text-sm font-medium mb-1">
          {t("guided_wizard.portfolio_name")}
        </label>
        <input
          type="text"
          value={portfolioName}
          onChange={(e) => setPortfolioName(e.target.value)}
          placeholder="My Growth Portfolio"
          className="glass-input w-full"
          maxLength={100}
        />
      </div>

      {/* Capital */}
      <div>
        <label className="block text-sm font-medium mb-1">
          {t("guided_wizard.initial_capital")} *
        </label>
        <div className="relative">
          <CurrencyDollar className="absolute left-3 top-1/2 -translate-y-1/2 h-5 w-5 text-muted-foreground" />
          <input
            type="number"
            value={capital}
            onChange={(e) => setCapital(e.target.value)}
            placeholder="10000"
            min="100"
            max="100000000"
            step="100"
            className="glass-input w-full pl-10"
          />
        </div>
        <p className="text-xs text-muted-foreground mt-1">Minimum $100</p>
      </div>

      {/* Time Horizon */}
      <div>
        <label className="block text-sm font-medium mb-1">
          {t("guided_wizard.time_horizon")}: {timeHorizon} {t("guided_wizard.years")}
        </label>
        <input
          type="range"
          value={timeHorizon}
          onChange={(e) => setTimeHorizon(Number(e.target.value))}
          min="1"
          max="30"
          step="1"
          className="w-full accent-primary"
        />
        <div className="flex justify-between text-xs text-muted-foreground">
          <span>1 {t("guided_wizard.years")}</span>
          <span>30 {t("guided_wizard.years")}</span>
        </div>
      </div>

      {/* Max Positions */}
      <div>
        <label className="block text-sm font-medium mb-1">
          {t("guided_wizard.max_positions")}: {maxPositions}
        </label>
        <input
          type="range"
          value={maxPositions}
          onChange={(e) => setMaxPositions(Number(e.target.value))}
          min="3"
          max="50"
          step="1"
          className="w-full accent-primary"
        />
        <div className="flex justify-between text-xs text-muted-foreground">
          <span>3</span>
          <span>50</span>
        </div>
      </div>
    </div>
  );
}

// ── Step 4: Market Preferences ────────────────────────────────────────────

function PreferencesStep({
  t,
  preferredSectors,
  excludedSectors,
  esgOnly,
  experienceLevel,
  onTogglePreferred,
  onToggleExcluded,
  onEsgChange,
  onExperienceChange,
}: {
  t: (key: string) => string;
  preferredSectors: string[];
  excludedSectors: string[];
  esgOnly: boolean;
  experienceLevel: ExperienceLevel;
  onTogglePreferred: (s: string) => void;
  onToggleExcluded: (s: string) => void;
  onEsgChange: (v: boolean) => void;
  onExperienceChange: (v: ExperienceLevel) => void;
}) {
  return (
    <div className="space-y-6">
      <SectionHeader title={t("guided_wizard.step_preferences")} />

      {/* Preferred Sectors */}
      <div>
        <p className="text-sm font-medium mb-2">
          {t("guided_wizard.preferred_sectors")}
        </p>
        <div className="flex flex-wrap gap-2">
          {SECTOR_OPTIONS.map((sector) => {
            const isSelected = preferredSectors.includes(sector);
            const isExcluded = excludedSectors.includes(sector);
            return (
              <button
                key={sector}
                onClick={() => onTogglePreferred(sector)}
                disabled={isExcluded}
                className={cn(
                  "px-3 py-1.5 rounded-full text-xs font-medium transition-all border",
                  isSelected
                    ? "border-emerald-500/50 bg-emerald-500/10 text-emerald-400"
                    : isExcluded
                      ? "opacity-30 cursor-not-allowed border-border"
                      : "border-border hover:border-emerald-500/40 text-muted-foreground",
                )}
              >
                {isSelected && "✓ "}
                {sector}
              </button>
            );
          })}
        </div>
      </div>

      {/* Excluded Sectors */}
      <div>
        <p className="text-sm font-medium mb-2">
          {t("guided_wizard.excluded_sectors")}
        </p>
        <div className="flex flex-wrap gap-2">
          {SECTOR_OPTIONS.map((sector) => {
            const isSelected = excludedSectors.includes(sector);
            const isPreferred = preferredSectors.includes(sector);
            return (
              <button
                key={sector}
                onClick={() => onToggleExcluded(sector)}
                disabled={isPreferred}
                className={cn(
                  "px-3 py-1.5 rounded-full text-xs font-medium transition-all border",
                  isSelected
                    ? "border-red-500/50 bg-red-500/10 text-red-400"
                    : isPreferred
                      ? "opacity-30 cursor-not-allowed border-border"
                      : "border-border hover:border-red-500/40 text-muted-foreground",
                )}
              >
                {isSelected && "✗ "}
                {sector}
              </button>
            );
          })}
        </div>
      </div>

      {/* ESG Toggle */}
      <div className="flex items-center gap-3 p-3 rounded-xl bg-muted/30 border border-border">
        <Leaf className="h-5 w-5 text-emerald-400 shrink-0" />
        <label className="flex-1 text-sm cursor-pointer" htmlFor="esg-toggle">
          {t("guided_wizard.esg_only")}
        </label>
        <input
          id="esg-toggle"
          type="checkbox"
          checked={esgOnly}
          onChange={(e) => onEsgChange(e.target.checked)}
          className="h-5 w-5 accent-primary rounded cursor-pointer"
        />
      </div>

      {/* Experience Level */}
      <div>
        <p className="text-sm font-medium mb-2">
          {t("guided_wizard.experience_level")}
        </p>
        <div className="grid grid-cols-3 gap-2">
          {(["beginner", "intermediate", "advanced"] as ExperienceLevel[]).map(
            (level) => (
              <button
                key={level}
                onClick={() => onExperienceChange(level)}
                className={cn(
                  "px-3 py-2 rounded-xl text-sm font-medium transition-all border",
                  experienceLevel === level
                    ? "border-primary bg-primary/10 text-primary"
                    : "border-border hover:border-primary/40 text-muted-foreground",
                )}
              >
                {t(`guided_wizard.${level}`)}
              </button>
            ),
          )}
        </div>
      </div>
    </div>
  );
}

// ── Step 5: Strategy Selection ────────────────────────────────────────────

function StrategyStep({
  t,
  recommendations,
  isLoading,
  selectedId,
  onSelect,
  onRefetch,
}: {
  t: (key: string) => string;
  recommendations: Array<{
    strategy_id: number;
    name: string;
    category: string;
    risk_level: string;
    suitability_score: number;
    expected_return: number;
    dynamic_expected_return: number | null;
    expected_volatility: number;
    expected_sharpe: number;
    description: string;
    match_reasons: string[];
    top_aligned_tickers: string[];
  }>;
  isLoading: boolean;
  selectedId: number | null;
  onSelect: (id: number) => void;
  onRefetch: () => void;
}) {
  if (isLoading) {
    return (
      <div className="flex flex-col items-center gap-4 py-16">
        <CircleNotch className="h-8 w-8 animate-spin text-primary" />
        <p className="text-sm text-muted-foreground">
          {t("guided_wizard.loading_recommendations")}
        </p>
      </div>
    );
  }

  if (recommendations.length === 0) {
    return (
      <div className="text-center py-12 space-y-4">
        <p className="text-muted-foreground">{t("guided_wizard.no_recommendations")}</p>
        <button onClick={onRefetch} className="btn-outline px-4 py-2 rounded-xl text-sm">
          {t("common.try_again")}
        </button>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <SectionHeader title={t("guided_wizard.recommended_strategies")} />

      <div className="space-y-3">
        {recommendations.slice(0, 5).map((rec) => {
          const isSelected = selectedId === rec.strategy_id;
          const returnPct = rec.dynamic_expected_return ?? rec.expected_return;
          return (
            <button
              key={rec.strategy_id}
              onClick={() => onSelect(rec.strategy_id)}
              className={cn(
                "w-full text-left p-4 rounded-xl border transition-all",
                isSelected
                  ? "border-primary bg-primary/10 ring-1 ring-primary/30"
                  : "border-border hover:border-primary/40",
              )}
            >
              <div className="flex items-start justify-between gap-3">
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 flex-wrap">
                    <p className="font-semibold text-sm">{rec.name}</p>
                    <span className="text-xs px-2 py-0.5 rounded-full bg-muted text-muted-foreground">
                      {rec.category}
                    </span>
                  </div>
                  <p className="text-xs text-muted-foreground mt-1 line-clamp-2">
                    {rec.description}
                  </p>
                  {rec.match_reasons.length > 0 && (
                    <div className="flex flex-wrap gap-1 mt-2">
                      {rec.match_reasons.slice(0, 3).map((reason, i) => (
                        <span
                          key={i}
                          className="text-[10px] px-1.5 py-0.5 rounded bg-emerald-500/10 text-emerald-400"
                        >
                          {reason}
                        </span>
                      ))}
                    </div>
                  )}
                  {rec.top_aligned_tickers.length > 0 && (
                    <p className="text-[10px] text-muted-foreground mt-1.5 font-mono">
                      Top: {rec.top_aligned_tickers.slice(0, 5).join(", ")}
                    </p>
                  )}
                </div>
                <div className="text-right shrink-0 space-y-1">
                  <div className="text-xs text-muted-foreground">
                    {t("guided_wizard.suitability_score")}
                  </div>
                  <div
                    className={cn(
                      "text-lg font-bold",
                      rec.suitability_score >= 80
                        ? "text-emerald-400"
                        : rec.suitability_score >= 60
                          ? "text-amber-400"
                          : "text-muted-foreground",
                    )}
                  >
                    {rec.suitability_score}%
                  </div>
                  <div className="text-[10px] text-muted-foreground space-y-0.5">
                    <div>
                      {t("guided_wizard.expected_return")}: {returnPct.toFixed(1)}%
                    </div>
                    <div>
                      {t("guided_wizard.expected_volatility")}:{" "}
                      {rec.expected_volatility.toFixed(1)}%
                    </div>
                  </div>
                </div>
              </div>
              {isSelected && (
                <div className="mt-2 pt-2 border-t border-primary/20 flex items-center gap-1 text-xs text-primary font-medium">
                  <CheckCircle className="h-4 w-4" weight="fill" />
                  {t("guided_wizard.selected")}
                </div>
              )}
            </button>
          );
        })}
      </div>
    </div>
  );
}
