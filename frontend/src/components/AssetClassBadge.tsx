"use client";

/**
 * AssetClassBadge — Displays a colour-coded pill for the asset class.
 *
 * Usage:
 *   <AssetClassBadge ticker="AAPL" />
 *   <AssetClassBadge assetClass="equity" />
 *
 * Supports: equity, etf, crypto, reit, treasury, forex, commodity, index
 */

import type { IconProps } from "@phosphor-icons/react";
import {
  CurrencyDollar,
  ChartPie,
  CurrencyBtc,
  Buildings,
  Bank,
  CurrencyCircleDollar,
  Cube,
  ChartLineUp,
  Question,
} from "@phosphor-icons/react";

/* ── Asset class metadata ─────────────────────────────────────────────── */

type AssetClass = "equity" | "etf" | "crypto" | "reit" | "treasury" | "forex" | "commodity" | "index" | "unknown";

interface AssetClassMeta {
  label: string;
  color: string;          // Tailwind badge class
  textColor: string;      // Tailwind text class
  icon: React.ForwardRefExoticComponent<IconProps & React.RefAttributes<SVGSVGElement>>;
}

const ASSET_CLASS_META: Record<AssetClass, AssetClassMeta> = {
  equity: {
    label: "Stock",
    color: "bg-blue-100 dark:bg-blue-500/20",
    textColor: "text-blue-700 dark:text-blue-300",
    icon: ChartLineUp,
  },
  etf: {
    label: "ETF",
    color: "bg-indigo-100 dark:bg-indigo-500/20",
    textColor: "text-indigo-700 dark:text-indigo-300",
    icon: ChartPie,
  },
  crypto: {
    label: "Crypto",
    color: "bg-orange-100 dark:bg-orange-500/20",
    textColor: "text-orange-700 dark:text-orange-300",
    icon: CurrencyBtc,
  },
  reit: {
    label: "REIT",
    color: "bg-emerald-100 dark:bg-emerald-500/20",
    textColor: "text-emerald-700 dark:text-emerald-300",
    icon: Buildings,
  },
  treasury: {
    label: "Treasury",
    color: "bg-slate-100 dark:bg-slate-500/20",
    textColor: "text-slate-700 dark:text-slate-300",
    icon: Bank,
  },
  forex: {
    label: "Forex",
    color: "bg-cyan-100 dark:bg-cyan-500/20",
    textColor: "text-cyan-700 dark:text-cyan-300",
    icon: CurrencyCircleDollar,
  },
  commodity: {
    label: "Commodity",
    color: "bg-amber-100 dark:bg-amber-500/20",
    textColor: "text-amber-700 dark:text-amber-300",
    icon: Cube,
  },
  index: {
    label: "Index",
    color: "bg-purple-100 dark:bg-purple-500/20",
    textColor: "text-purple-700 dark:text-purple-300",
    icon: ChartLineUp,
  },
  unknown: {
    label: "Asset",
    color: "bg-gray-100 dark:bg-gray-500/20",
    textColor: "text-gray-700 dark:text-gray-300",
    icon: Question,
  },
};

/* ── Detection heuristics ─────────────────────────────────────────────── */

const CRYPTO_TICKERS = new Set(["BTC-USD", "ETH-USD", "SOL-USD", "ADA-USD", "DOT-USD", "AVAX-USD", "MATIC-USD", "LINK-USD", "XRP-USD", "DOGE-USD", "SHIB-USD", "BNB-USD"]);
const INDEX_TICKERS = new Set(["^GSPC", "^DJI", "^IXIC", "^RUT", "^VIX", "^FTSE", "^GDAXI", "^N225", "^HSI", "SPY", "QQQ", "DIA", "IWM"]);
const TREASURY_TICKERS = new Set(["^TNX", "^TYX", "^FVX", "^IRX", "TLT", "IEF", "SHY", "BIL", "GOVT"]);
const REIT_TICKERS = new Set(["VNQ", "SCHH", "IYR", "XLRE", "O", "AMT", "PLD", "CCI", "EQIX", "PSA", "SPG", "DLR"]);
const ETF_SUFFIXES = ["-USD", ".L", ".AX"];

export function detectAssetClassFromTicker(ticker: string): AssetClass {
  const upper = ticker.toUpperCase();
  if (CRYPTO_TICKERS.has(upper) || upper.endsWith("-USD")) return "crypto";
  if (INDEX_TICKERS.has(upper) || upper.startsWith("^")) return "index";
  if (TREASURY_TICKERS.has(upper)) return "treasury";
  if (REIT_TICKERS.has(upper)) return "reit";
  // Common ETF patterns — 3-4 letter tickers that are known ETFs
  const knownETFs = new Set(["SPY", "QQQ", "DIA", "IWM", "VTI", "VOO", "VEA", "VWO", "BND", "AGG", "GLD", "SLV", "USO", "UNG", "XLF", "XLK", "XLE", "XLV", "XLI", "XLU", "XLP", "XLY", "XLB", "ARKK", "ARKW", "ARKG", "ARKF", "IBIT", "FBTC"]);
  if (knownETFs.has(upper)) return "etf";
  // Commodity ETFs
  const commodityETFs = new Set(["GLD", "SLV", "USO", "UNG", "DBC", "DBA", "PDBC", "CORN", "WEAT", "SOYB"]);
  if (commodityETFs.has(upper)) return "commodity";
  return "equity";
}

/* ── Component ─────────────────────────────────────────────────────────── */

interface AssetClassBadgeProps {
  /** Ticker symbol — used to auto-detect asset class */
  ticker?: string;
  /** Explicit asset class override */
  assetClass?: string;
  /** Size variant */
  size?: "sm" | "md" | "lg";
  /** Additional CSS classes */
  className?: string;
}

export function AssetClassBadge({ ticker, assetClass, size = "md", className = "" }: AssetClassBadgeProps) {
  const detected: AssetClass = (assetClass as AssetClass) || (ticker ? detectAssetClassFromTicker(ticker) : "unknown");
  const meta = ASSET_CLASS_META[detected] || ASSET_CLASS_META.unknown;
  const Icon = meta.icon;

  const sizeClasses = {
    sm: "text-[10px] px-2 py-0.5 gap-1",
    md: "text-xs px-2.5 py-1 gap-1.5",
    lg: "text-sm px-3 py-1.5 gap-2",
  };

  const iconSizes = { sm: 10, md: 12, lg: 14 };

  return (
    <span
      className={`inline-flex items-center rounded-full font-medium ${meta.color} ${meta.textColor} ${sizeClasses[size]} ${className}`}
      title={`Asset class: ${meta.label}`}
    >
      <Icon size={iconSizes[size]} weight="bold" />
      {meta.label}
    </span>
  );
}
