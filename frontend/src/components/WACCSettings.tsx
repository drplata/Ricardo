"use client";

import { useState, useCallback, useEffect, useMemo } from "react";
import type { WACCInput } from "@/types/api";
import {
  Sliders,
  CaretDown,
  CaretUp,
  Info,
  Percent,
  Calculator,
} from "@phosphor-icons/react";

// ─── Types ───────────────────────────────────────────────────────────

type WACCMode = "default" | "direct" | "components";

interface WACCSettingsProps {
  /** Called whenever the resolved WACC config changes. */
  onChange: (wacc: WACCInput | null) => void;
  /** Initial collapsed state (default true). */
  initialCollapsed?: boolean;
}

// ─── Helpers ─────────────────────────────────────────────────────────

const DEFAULT_COMPONENTS = {
  riskFreeRate: 4.25,
  beta: 1.0,
  equityRiskPremium: 5.5,
  costOfDebt: 5.0,
  taxRate: 21.0,
  debtRatio: 30.0,
};

function computeCostOfEquity(rf: number, beta: number, erp: number): number {
  return rf + beta * erp;
}

function computeWACC(
  ke: number,
  kd: number,
  tax: number,
  debtRatio: number,
): number {
  const wd = debtRatio / 100;
  const we = 1 - wd;
  return we * (ke / 100) + wd * (kd / 100) * (1 - tax / 100);
}

// ─── Component ───────────────────────────────────────────────────────

export function WACCSettings({ onChange, initialCollapsed = true }: WACCSettingsProps) {
  const [collapsed, setCollapsed] = useState(initialCollapsed);
  const [mode, setMode] = useState<WACCMode>("default");

  // Direct mode
  const [directPercent, setDirectPercent] = useState<string>("10");

  // Component mode
  const [riskFreeRate, setRiskFreeRate] = useState(DEFAULT_COMPONENTS.riskFreeRate.toString());
  const [beta, setBeta] = useState(DEFAULT_COMPONENTS.beta.toString());
  const [equityRiskPremium, setEquityRiskPremium] = useState(DEFAULT_COMPONENTS.equityRiskPremium.toString());
  const [costOfDebt, setCostOfDebt] = useState(DEFAULT_COMPONENTS.costOfDebt.toString());
  const [taxRate, setTaxRate] = useState(DEFAULT_COMPONENTS.taxRate.toString());
  const [debtRatio, setDebtRatio] = useState(DEFAULT_COMPONENTS.debtRatio.toString());

  // Computed preview for component mode
  const computedPreview = useMemo(() => {
    const rf = parseFloat(riskFreeRate) || 0;
    const b = parseFloat(beta) || 0;
    const erp = parseFloat(equityRiskPremium) || 0;
    const kd = parseFloat(costOfDebt) || 0;
    const tax = parseFloat(taxRate) || 0;
    const dr = parseFloat(debtRatio) || 0;

    const ke = computeCostOfEquity(rf, b, erp);
    const wacc = computeWACC(ke, kd, tax, dr);

    return { ke, wacc: wacc * 100 };
  }, [riskFreeRate, beta, equityRiskPremium, costOfDebt, taxRate, debtRatio]);

  // Build and emit WACC config whenever inputs change
  const buildConfig = useCallback((): WACCInput | null => {
    if (mode === "default") return null;

    if (mode === "direct") {
      const val = parseFloat(directPercent);
      if (isNaN(val) || val <= 0 || val > 100) return null;
      return { wacc_override: val / 100 };
    }

    // Component mode
    const rf = parseFloat(riskFreeRate);
    const b = parseFloat(beta);
    const erp = parseFloat(equityRiskPremium);
    const kd = parseFloat(costOfDebt);
    const tax = parseFloat(taxRate);
    const dr = parseFloat(debtRatio);

    if ([rf, b, erp].some(isNaN)) return null;

    const config: WACCInput = {
      risk_free_rate: rf / 100,
      beta: b,
      equity_risk_premium: erp / 100,
    };

    if (!isNaN(kd)) config.cost_of_debt = kd / 100;
    if (!isNaN(tax)) config.tax_rate = tax / 100;
    if (!isNaN(dr)) config.debt_ratio = dr / 100;

    return config;
  }, [mode, directPercent, riskFreeRate, beta, equityRiskPremium, costOfDebt, taxRate, debtRatio]);

  useEffect(() => {
    onChange(buildConfig());
  }, [buildConfig, onChange]);

  return (
    <div className="bg-card rounded-xl border border-border overflow-hidden">
      {/* Header — always visible */}
      <button
        type="button"
        onClick={() => setCollapsed(!collapsed)}
        className="w-full flex items-center justify-between px-4 py-3 hover:bg-muted/50 transition-colors"
      >
        <div className="flex items-center gap-2 text-sm font-medium text-foreground">
          <Sliders size={16} weight="bold" className="text-primary" />
          <span>WACC Settings</span>
          {mode !== "default" && (
            <span className="px-2 py-0.5 rounded-full text-xs font-medium bg-primary/10 text-primary">
              Custom: {mode === "direct"
                ? `${directPercent}%`
                : `${computedPreview.wacc.toFixed(2)}%`}
            </span>
          )}
          {mode === "default" && (
            <span className="text-xs text-muted-foreground">(Default: 10%)</span>
          )}
        </div>
        {collapsed ? (
          <CaretDown size={16} className="text-muted-foreground" />
        ) : (
          <CaretUp size={16} className="text-muted-foreground" />
        )}
      </button>

      {/* Body — collapsible */}
      {!collapsed && (
        <div className="px-4 pb-4 border-t border-border">
          {/* Mode selector */}
          <div className="flex gap-2 mt-3 mb-4">
            {(["default", "direct", "components"] as const).map((m) => (
              <button
                key={m}
                type="button"
                onClick={() => setMode(m)}
                className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${
                  mode === m
                    ? "bg-primary text-primary-foreground"
                    : "bg-muted text-muted-foreground hover:bg-muted/80"
                }`}
              >
                {m === "default" && "Default (10%)"}
                {m === "direct" && (
                  <>
                    <Percent size={12} weight="bold" /> Direct Input
                  </>
                )}
                {m === "components" && (
                  <>
                    <Calculator size={12} weight="bold" /> CAPM / Components
                  </>
                )}
              </button>
            ))}
          </div>

          {/* Default info */}
          {mode === "default" && (
            <div className="flex items-start gap-2 p-3 rounded-lg bg-muted/50 text-sm text-muted-foreground">
              <Info size={16} weight="fill" className="mt-0.5 shrink-0 text-primary" />
              <p>
                Using the default WACC of <strong>10%</strong> for DCF discounting.
                Switch to &ldquo;Direct Input&rdquo; to set a custom rate, or &ldquo;CAPM / Components&rdquo; to calculate from individual inputs.
              </p>
            </div>
          )}

          {/* Direct input */}
          {mode === "direct" && (
            <div className="space-y-3">
              <label className="block">
                <span className="text-xs font-medium text-muted-foreground">WACC (%)</span>
                <div className="mt-1 relative">
                  <input
                    type="number"
                    min={0.1}
                    max={100}
                    step={0.1}
                    value={directPercent}
                    onChange={(e) => setDirectPercent(e.target.value)}
                    className="w-full bg-background border border-border rounded-lg px-3 py-2 pr-8 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-primary/40"
                    placeholder="10"
                  />
                  <span className="absolute right-3 top-1/2 -translate-y-1/2 text-xs text-muted-foreground">%</span>
                </div>
              </label>
              <p className="text-xs text-muted-foreground">
                This rate will be used to discount projected free cash flows in the DCF model.
              </p>
            </div>
          )}

          {/* Component inputs */}
          {mode === "components" && (
            <div className="space-y-4">
              {/* Cost of Equity (CAPM) */}
              <div>
                <h4 className="text-xs font-semibold text-foreground uppercase tracking-wide mb-2">
                  Cost of Equity (CAPM)
                </h4>
                <div className="grid grid-cols-3 gap-3">
                  <label className="block">
                    <span className="text-xs text-muted-foreground">Risk-Free Rate (%)</span>
                    <input
                      type="number"
                      min={0}
                      max={30}
                      step={0.01}
                      value={riskFreeRate}
                      onChange={(e) => setRiskFreeRate(e.target.value)}
                      className="mt-1 w-full bg-background border border-border rounded-lg px-3 py-2 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-primary/40"
                    />
                  </label>
                  <label className="block">
                    <span className="text-xs text-muted-foreground">Beta (β)</span>
                    <input
                      type="number"
                      min={-2}
                      max={10}
                      step={0.01}
                      value={beta}
                      onChange={(e) => setBeta(e.target.value)}
                      className="mt-1 w-full bg-background border border-border rounded-lg px-3 py-2 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-primary/40"
                    />
                  </label>
                  <label className="block">
                    <span className="text-xs text-muted-foreground">Equity Risk Premium (%)</span>
                    <input
                      type="number"
                      min={0}
                      max={30}
                      step={0.01}
                      value={equityRiskPremium}
                      onChange={(e) => setEquityRiskPremium(e.target.value)}
                      className="mt-1 w-full bg-background border border-border rounded-lg px-3 py-2 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-primary/40"
                    />
                  </label>
                </div>
                <p className="mt-1 text-xs text-muted-foreground">
                  Ke = Rf + β × ERP = <strong>{computedPreview.ke.toFixed(2)}%</strong>
                </p>
              </div>

              {/* Capital Structure */}
              <div>
                <h4 className="text-xs font-semibold text-foreground uppercase tracking-wide mb-2">
                  Capital Structure
                </h4>
                <div className="grid grid-cols-3 gap-3">
                  <label className="block">
                    <span className="text-xs text-muted-foreground">Cost of Debt (%)</span>
                    <input
                      type="number"
                      min={0}
                      max={50}
                      step={0.01}
                      value={costOfDebt}
                      onChange={(e) => setCostOfDebt(e.target.value)}
                      className="mt-1 w-full bg-background border border-border rounded-lg px-3 py-2 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-primary/40"
                    />
                  </label>
                  <label className="block">
                    <span className="text-xs text-muted-foreground">Tax Rate (%)</span>
                    <input
                      type="number"
                      min={0}
                      max={100}
                      step={0.1}
                      value={taxRate}
                      onChange={(e) => setTaxRate(e.target.value)}
                      className="mt-1 w-full bg-background border border-border rounded-lg px-3 py-2 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-primary/40"
                    />
                  </label>
                  <label className="block">
                    <span className="text-xs text-muted-foreground">Debt Ratio (D/(D+E) %)</span>
                    <input
                      type="number"
                      min={0}
                      max={100}
                      step={0.1}
                      value={debtRatio}
                      onChange={(e) => setDebtRatio(e.target.value)}
                      className="mt-1 w-full bg-background border border-border rounded-lg px-3 py-2 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-primary/40"
                    />
                  </label>
                </div>
              </div>

              {/* Preview */}
              <div className="p-3 rounded-lg bg-primary/5 border border-primary/20">
                <div className="flex items-center justify-between">
                  <span className="text-sm font-medium text-foreground">Computed WACC</span>
                  <span className="text-lg font-bold text-primary">
                    {computedPreview.wacc.toFixed(2)}%
                  </span>
                </div>
                <p className="mt-1 text-xs text-muted-foreground">
                  WACC = E/(E+D) × Ke + D/(E+D) × Kd × (1 − T)
                </p>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
