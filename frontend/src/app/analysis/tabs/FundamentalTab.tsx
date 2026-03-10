"use client";

import { useState, useEffect, useRef, useCallback } from "react";
import dynamic from "next/dynamic";
import { AIProfessorButton } from "@/components/AIProfessorButton";
import { EmptyState } from "@/components/ui/EmptyState";
import { Warning, PencilSimple, X } from "@phosphor-icons/react";
import { VERDICT_COLORS } from "../types";
import type { FundamentalData } from "../types";
import type { WACCInput } from "@/types/api";

const DynamicFallback = () => (
  <div className="p-4 text-center text-sm text-muted-foreground">
    Component unavailable — try refreshing the page.
  </div>
);
const InsiderTransactions = dynamic(
  () => import("@/components/InsiderTransactions").catch(() => ({ default: DynamicFallback })),
  { ssr: false },
);

interface FundamentalTabProps {
  data: FundamentalData | null;
  symbol: string | null;
  onReanalyze?: (wacc: WACCInput) => void;
}

/**
 * Fundamental analysis tab — valuation models, key ratios, insider transactions.
 */
export function FundamentalTab({ data, symbol, onReanalyze }: FundamentalTabProps) {
  const [showDCFModal, setShowDCFModal] = useState(false);
  const dcfModalRef = useRef<HTMLDivElement>(null);
  const closeDCFModal = useCallback(() => setShowDCFModal(false), []);

  // Escape key to close DCF modal
  useEffect(() => {
    if (!showDCFModal) return;
    const handler = (e: KeyboardEvent) => {
      if (e.key === "Escape") closeDCFModal();
    };
    document.addEventListener("keydown", handler);
    // Focus the modal for accessibility
    dcfModalRef.current?.focus();
    return () => document.removeEventListener("keydown", handler);
  }, [showDCFModal, closeDCFModal]);

  // Editable DCF assumption state
  const wc = data?.wacc_components;
  const [dcfRiskFree, setDcfRiskFree] = useState(wc?.risk_free_rate != null ? (wc.risk_free_rate * 100).toFixed(2) : "4.30");
  const [dcfBeta, setDcfBeta] = useState(wc?.beta != null ? wc.beta.toFixed(2) : "1.00");
  const [dcfERP, setDcfERP] = useState(wc?.equity_risk_premium != null ? (wc.equity_risk_premium * 100).toFixed(2) : "4.70");
  const [dcfCostDebt, setDcfCostDebt] = useState(wc?.cost_of_debt != null ? (wc.cost_of_debt * 100).toFixed(2) : "5.00");
  const [dcfTaxRate, setDcfTaxRate] = useState(wc?.tax_rate != null ? (wc.tax_rate * 100).toFixed(2) : "25.00");
  const [dcfDebtRatio, setDcfDebtRatio] = useState(wc?.debt_weight != null ? (wc.debt_weight * 100).toFixed(2) : "0.00");

  // Re-sync editable fields when new data arrives from server
  useEffect(() => {
    const w = data?.wacc_components;
    if (w) {
      if (w.risk_free_rate != null) setDcfRiskFree((w.risk_free_rate * 100).toFixed(2));
      if (w.beta != null) setDcfBeta(w.beta.toFixed(2));
      if (w.equity_risk_premium != null) setDcfERP((w.equity_risk_premium * 100).toFixed(2));
      if (w.cost_of_debt != null) setDcfCostDebt((w.cost_of_debt * 100).toFixed(2));
      if (w.tax_rate != null) setDcfTaxRate((w.tax_rate * 100).toFixed(2));
      if (w.debt_weight != null) setDcfDebtRatio((w.debt_weight * 100).toFixed(2));
    }
  }, [data?.wacc_components]);

  // Live WACC preview
  const rf = parseFloat(dcfRiskFree) / 100 || 0;
  const beta = parseFloat(dcfBeta) || 1;
  const erp = parseFloat(dcfERP) / 100 || 0;
  const kd = parseFloat(dcfCostDebt) / 100 || 0;
  const tax = parseFloat(dcfTaxRate) / 100 || 0;
  const wd = parseFloat(dcfDebtRatio) / 100 || 0;
  const ke = rf + beta * erp;
  const we = 1 - wd;
  const previewWacc = we * ke + wd * kd * (1 - tax);

  const handleApply = () => {
    if (onReanalyze) {
      onReanalyze({
        risk_free_rate: rf,
        beta,
        equity_risk_premium: erp,
        cost_of_debt: kd,
        tax_rate: tax,
        debt_ratio: wd,
      });
    }
    setShowDCFModal(false);
  };

  if (!data) {
    return (
      <EmptyState
        icon={<Warning size={32} />}
        title="No fundamental data"
        description="Fundamental analysis data is not yet available. Run an analysis first."
      />
    );
  }

  const isETF = data.verdict === "ETF_INDEX";
  const price = Number(data.current_price) || 0;

  return (
    <div role="tabpanel" id="tabpanel-fundamental" aria-labelledby="tab-fundamental" className="space-y-6">
      {/* Verdict */}
      <div className={`p-4 rounded-lg border-l-4 ${
        VERDICT_COLORS[data.verdict]?.bg || "bg-background"
      } ${VERDICT_COLORS[data.verdict]?.border || "border-border"}`}>
        <div className="flex items-center justify-between">
          <div>
            <span className={`text-xl font-bold ${VERDICT_COLORS[data.verdict]?.text || "text-foreground"}`}>
              {data.verdict}
            </span>
            {!isETF && (
              <span className="text-muted-foreground ml-3">
                Confidence: {(Number(data.confidence) || 0).toFixed(1)}% | Upside: {((Number(data.upside_potential) || 0) * 100).toFixed(1)}%
              </span>
            )}
          </div>
          {price > 0 && (
            <span className="text-lg font-semibold">${price.toFixed(2)}</span>
          )}
        </div>
      </div>

      {isETF ? (
        <div className="glass-card rounded-xl p-4">
          <p className="text-primary">
            <strong>ETF/Index Fund:</strong> Traditional fundamental valuation (DCF, DDM) doesn&apos;t apply.
            Consider analyzing the underlying holdings instead.
          </p>
        </div>
      ) : (
        <>
          {/* Valuation Models */}
          <div>
            <h4 className="text-sm font-semibold text-foreground uppercase tracking-wider mb-3 flex items-center gap-2">
              Valuation Models
              <AIProfessorButton concept="Stock Valuation Models" context="DCF, DDM, and comparable analysis" />
            </h4>
            <div className="grid grid-cols-2 sm:grid-cols-5 gap-4 stagger-in">
              {/* Our DCF — clickable to edit assumptions */}
              <button
                type="button"
                onClick={() => setShowDCFModal(true)}
                className="glass-card rounded-xl p-4 text-center relative group hover:ring-2 hover:ring-primary/40 transition-all cursor-pointer"
              >
                <p className="text-sm text-muted-foreground mb-1 flex items-center justify-center gap-1">
                  Our DCF
                  <PencilSimple size={12} className="opacity-0 group-hover:opacity-100 transition-opacity text-primary" />
                </p>
                {Number(data.dcf_value) > 0 ? (
                  <>
                    <p className="text-xl font-bold text-foreground">${Number(data.dcf_value).toFixed(2)}</p>
                    {price > 0 && (
                      <p className={`text-sm ${Number(data.dcf_value) > price ? "text-green-600" : "text-red-600"}`}>
                        {((Number(data.dcf_value) / price - 1) * 100).toFixed(1)}%
                      </p>
                    )}
                  </>
                ) : (
                  <p className="text-lg text-muted-foreground">N/A</p>
                )}
                <span className="absolute bottom-1 left-0 right-0 text-[10px] text-primary/60 opacity-0 group-hover:opacity-100 transition-opacity">
                  Click to edit
                </span>
              </button>

              {/* FMP DCF */}
              <div className="glass-card rounded-xl p-4 text-center">
                <p className="text-sm text-muted-foreground mb-1 flex items-center justify-center gap-1">
                  FMP DCF
                  <AIProfessorButton concept="FMP Institutional DCF" size="sm" />
                </p>
                {Number(data.fmp_dcf_value) > 0 ? (
                  <>
                    <p className="text-xl font-bold text-foreground">${Number(data.fmp_dcf_value).toFixed(2)}</p>
                    {price > 0 && (
                      <p className={`text-sm ${Number(data.fmp_dcf_value) > price ? "text-green-600" : "text-red-600"}`}>
                        {((Number(data.fmp_dcf_value) / price - 1) * 100).toFixed(1)}%
                      </p>
                    )}
                    <span className="text-[10px] text-muted-foreground/60">via Financial Modeling Prep</span>
                  </>
                ) : (
                  <p className="text-lg text-muted-foreground">N/A</p>
                )}
              </div>

              {/* Other models */}
              {[
                { label: "DDM Value", value: Number(data.ddm_value) || 0, concept: "Dividend Discount Model (DDM)" },
                { label: "Comparable", value: Number(data.comparable_value) || 0, concept: "Comparable Company Analysis" },
                { label: "Intrinsic Value", value: Number(data.intrinsic_value) || 0, concept: "Intrinsic Value" },
              ].map((item) => (
                <div key={item.label} className="glass-card rounded-xl p-4 text-center">
                  <p className="text-sm text-muted-foreground mb-1 flex items-center justify-center gap-1">
                    {item.label}
                    <AIProfessorButton concept={item.concept} size="sm" />
                  </p>
                  {item.value > 0 ? (
                    <>
                      <p className="text-xl font-bold text-foreground">${item.value.toFixed(2)}</p>
                      {price > 0 && (
                        <p className={`text-sm ${item.value > price ? "text-green-600" : "text-red-600"}`}>
                          {((item.value / price - 1) * 100).toFixed(1)}%
                        </p>
                      )}
                    </>
                  ) : (
                    <p className="text-lg text-muted-foreground">N/A</p>
                  )}
                </div>
              ))}
            </div>
          </div>

          {/* DCF Assumptions Modal */}
          {showDCFModal && (
            <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm" role="presentation" onClick={closeDCFModal}>
              <div ref={dcfModalRef} role="dialog" aria-modal="true" aria-label="DCF Assumptions" tabIndex={-1} className="glass-card rounded-2xl shadow-2xl w-full max-w-md mx-4 p-6 outline-none" onClick={(e) => e.stopPropagation()}>
                <div className="flex items-center justify-between mb-4">
                  <h3 className="text-lg font-bold text-foreground">DCF Assumptions</h3>
                  <button type="button" onClick={closeDCFModal} className="p-1 rounded hover:bg-muted transition-colors" aria-label="Close DCF assumptions">
                    <X size={20} className="text-muted-foreground" />
                  </button>
                </div>
                <p className="text-sm text-muted-foreground mb-4">
                  Edit the variables used to calculate WACC and re-run the valuation.
                </p>
                <div className="space-y-3">
                  {[
                    { label: "Risk-Free Rate (%)", value: dcfRiskFree, setter: setDcfRiskFree, hint: "10Y US Treasury" },
                    { label: "Beta (β)", value: dcfBeta, setter: setDcfBeta, hint: "Company beta" },
                    { label: "Equity Risk Premium (%)", value: dcfERP, setter: setDcfERP, hint: "Damodaran ERP" },
                    { label: "Cost of Debt (%)", value: dcfCostDebt, setter: setDcfCostDebt, hint: "Pre-tax Rd" },
                    { label: "Tax Rate (%)", value: dcfTaxRate, setter: setDcfTaxRate, hint: "Corporate tax" },
                    { label: "Debt Ratio D/(D+E) (%)", value: dcfDebtRatio, setter: setDcfDebtRatio, hint: "Capital structure" },
                  ].map((field) => (
                    <div key={field.label}>
                      <label className="flex items-center justify-between text-sm text-foreground">
                        <span>{field.label}</span>
                        <span className="text-xs text-muted-foreground">{field.hint}</span>
                      </label>
                      <input
                        type="number"
                        step="0.01"
                        value={field.value}
                        onChange={(e) => field.setter(e.target.value)}
                        className="w-full mt-1 glass-input text-sm"
                      />
                    </div>
                  ))}
                </div>
                {/* Live WACC preview */}
                <div className="mt-4 p-3 bg-primary/5 rounded-lg border border-primary/20">
                  <div className="flex items-center justify-between">
                    <span className="text-sm font-medium text-foreground">Computed WACC</span>
                    <span className="text-lg font-bold text-primary">{(previewWacc * 100).toFixed(2)}%</span>
                  </div>
                  <p className="text-xs text-muted-foreground mt-1">
                    Ke = {(ke * 100).toFixed(2)}% | Kd = {(kd * 100).toFixed(2)}% | E/V = {(we * 100).toFixed(1)}% | D/V = {(wd * 100).toFixed(1)}%
                  </p>
                </div>
                <div className="flex gap-3 mt-5">
                  <button
                    type="button"
                    onClick={closeDCFModal}
                    className="flex-1 px-4 py-2 text-sm border border-border rounded-lg text-foreground hover:bg-muted transition-colors"
                  >
                    Cancel
                  </button>
                  <button
                    type="button"
                    onClick={handleApply}
                    className="flex-1 px-4 py-2 text-sm btn-accent rounded-lg transition-colors font-medium"
                  >
                    Re-analyze with WACC
                  </button>
                </div>
              </div>
            </div>
          )}

          {/* Key Ratios */}
          {data.ratios && Object.keys(data.ratios).length > 0 && (
            <div>
              <h4 className="text-sm font-semibold text-foreground uppercase tracking-wider mb-3 flex items-center gap-2">
                Key Financial Ratios
                <AIProfessorButton concept="Financial Ratios" context="Ratios used to evaluate company performance" />
              </h4>
              <div className="grid grid-cols-2 md:grid-cols-4 gap-4 stagger-in">
                {Object.entries(data.ratios).slice(0, 8).map(([name, value]) => (
                  <div key={name} className="glass-card rounded-xl p-3">
                    <p className="text-xs text-muted-foreground uppercase flex items-center gap-1">
                      {name.replace(/_/g, " ")}
                      <AIProfessorButton concept={name.replace(/_/g, " ")} size="sm" />
                    </p>
                    <p className="text-lg font-semibold text-foreground">
                      {typeof value === "number" ? value.toFixed(2) : (value != null ? String(value) : "N/A")}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Summary */}
          {data.summary && (
            <div className="glass-card rounded-xl p-4">
              <h4 className="text-sm font-semibold text-foreground mb-2">Analysis Summary</h4>
              <p className="text-muted-foreground">{data.summary}</p>
            </div>
          )}
        </>
      )}

      {/* Insider Trading Activity */}
      {symbol && (
        <div className="mt-6">
          <InsiderTransactions ticker={symbol} />
        </div>
      )}
    </div>
  );
}
