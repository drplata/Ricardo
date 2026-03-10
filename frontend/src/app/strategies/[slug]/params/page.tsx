import StrategyParamsClient from "./StrategyParamsClient";

const API_URL =
  process.env.NEXT_PUBLIC_API_URL || "https://api.strategy-investor.com";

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
  } catch {
    /* API unavailable at build time — use fallback */
  }

  const fallbackSlugs = [
    "deep-value-investing",
    "garp-growth-reasonable-price",
    "dividend-growth",
    "high-growth-momentum",
    "quality-factor",
    "low-volatility",
    "risk-parity",
    "trend-following",
    "magic-formula",
    "wide-moat",
  ];
  return fallbackSlugs.map((slug) => ({ slug }));
}

export default async function StrategyParamsPage({
  params,
}: {
  params: Promise<{ slug: string }>;
}) {
  const { slug } = await params;
  return <StrategyParamsClient slug={slug} />;
}
