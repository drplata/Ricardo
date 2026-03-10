import StrategyDetailClient from "./StrategyDetailClient";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "https://api.strategy-investor.com";

// Generate static params for all strategy slugs
// Fetches from the API at build time, with a hardcoded fallback
export async function generateStaticParams() {
  try {
    const res = await fetch(`${API_URL}/api/v1/strategies?limit=200`, {
      next: { revalidate: 0 },
    });
    if (res.ok) {
      const data = await res.json();
      const slugs: string[] = (data.strategies || []).map(
        (s: { slug: string }) => s.slug
      );
      if (slugs.length > 0) {
        return slugs.map((slug) => ({ slug }));
      }
    }
  } catch (err) {
    console.warn("[generateStaticParams] Could not fetch strategies from API, using fallback list:", err);
  }

  // Fallback: hardcoded list matching current DB slugs
  const fallbackSlugs = [
    "52-week-high-momentum",
    "60-40-balanced",
    "acquirers-multiple",
    "activist-investing",
    "all-weather-portfolio",
    "aqr-style-premia",
    "artificial-intelligence-leaders",
    "buyback-champions",
    "capital-efficiency",
    "carbon-transition",
    "clean-energy-transition",
    "commodity-momentum",
    "consistent-earners",
    "contrarian-value",
    "convertible-arbitrage",
    "covered-call-income",
    "currency-carry",
    "deep-value-investing",
    "defensive-rotation",
    "disruptive-innovation",
    "dividend-growth",
    "dividend-value",
    "dogs-of-the-dow",
    "dual-momentum",
    "earnings-momentum",
    "emerging-growth-leaders",
    "emerging-markets-value",
    "esg-integration",
    "esg-leaders",
    "exclusionary-screening",
    "f-score-value",
    "factor-timing",
    "fama-french-3-factor",
    "fama-french-5-factor",
    "garp-growth-reasonable-price",
    "global-macro-discretionary",
    "golden-butterfly",
    "healthcare-innovation",
    "high-beta",
    "high-growth-momentum",
    "high-yield-dividend",
    "impact-investing",
    "index-inclusion",
    "insider-buying",
    "international-developed-value",
    "leveraged-etf-decay",
    "long-short-equity",
    "low-volatility",
    "low-volatility-quality",
    "machine-learning-alpha",
    "magic-formula",
    "managed-volatility",
    "market-neutral",
    "mean-reversion-rsi",
    "merger-arbitrage",
    "micro-cap",
    "minimum-variance",
    "moving-average-crossover",
    "net-net-working-capital",
    "option-premium-selling",
    "permanent-portfolio",
    "post-earnings-drift",
    "preferred-stock-income",
    "price-momentum-12m",
    "quality-factor",
    "quality-growth",
    "quality-value-momentum",
    "reit-income",
    "relative-strength-sector",
    "risk-parity",
    "seasonal-trading",
    "sector-rotation",
    "small-cap-growth",
    "small-cap-value",
    "spin-off-investing",
    "statistical-arbitrage",
    "systematic-global-macro",
    "tail-risk-hedging",
    "technology-leaders",
    "treasury-rotation",
    "trend-following",
    "turtle-trading",
    "value-momentum-combo",
    "vix-term-structure",
    "vix-timing",
    "volatility-targeting",
    "wide-moat",
  ];

  return fallbackSlugs.map((slug) => ({ slug }));
}

// Server component wrapper
export default async function StrategyDetailPage({
  params,
}: {
  params: Promise<{ slug: string }>;
}) {
  const { slug } = await params;
  return <StrategyDetailClient slug={slug} />;
}
