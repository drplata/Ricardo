"""
Seed origin_paragraph for all 87 investment strategies.

Maps each strategy category to an origin paragraph describing the
intellectual heritage and key figures behind the approach.

Run: python scripts/seed_origin_paragraphs.py
"""

from __future__ import annotations

import sys
from pathlib import Path

# Ensure the project root is on sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select

from src.database.connection import SessionLocal
from src.database.strategy_models import InvestmentStrategy, StrategyCategory

# ── Category-level origin texts ──────────────────────────────────────────────

ORIGINS: dict[str, str] = {
    StrategyCategory.VALUE: (
        "Value investing traces its roots to Benjamin Graham and David Dodd, "
        "who formalized the approach in their 1934 book 'Security Analysis'. "
        "Graham's later work, 'The Intelligent Investor' (1949), popularized "
        "the concept of buying securities below their intrinsic value with a "
        "margin of safety. Warren Buffett, Graham's most famous student, "
        "evolved the methodology by incorporating qualitative factors like "
        "competitive moats and management quality, as taught by Charlie Munger."
    ),
    StrategyCategory.GROWTH: (
        "Growth investing was pioneered by Thomas Rowe Price Jr. in the 1930s, "
        "who advocated investing in well-managed companies with earnings growth "
        "exceeding the overall economy. Philip Fisher's 1958 book 'Common Stocks "
        "and Uncommon Profits' further developed the framework by emphasizing "
        "qualitative research (the 'scuttlebutt' method) and holding high-growth "
        "companies for extended periods. Peter Lynch later popularized the "
        "approach for retail investors through his tenure at Fidelity Magellan Fund."
    ),
    StrategyCategory.MOMENTUM: (
        "Momentum investing is grounded in academic research by Jegadeesh and "
        "Titman (1993), who demonstrated that stocks with strong recent "
        "performance tend to continue outperforming over 3-to-12-month horizons. "
        "The strategy has roots in relative strength analysis dating to the early "
        "20th century. Cliff Asness and AQR Capital Management brought momentum "
        "into the institutional mainstream, combining it with value in their "
        "multi-factor frameworks. The behavioral finance work of Daniel Kahneman "
        "and Amos Tversky helps explain the persistence of momentum through "
        "cognitive biases such as anchoring and herding."
    ),
    StrategyCategory.INCOME: (
        "Income-focused investing has a long history rooted in the tradition "
        "of dividend investing. John D. Rockefeller famously said dividends "
        "were the only thing that gave him pleasure. The modern approach was "
        "shaped by Jeremy Siegel's research in 'Stocks for the Long Run' (1994) "
        "showing dividend-paying stocks' superior long-term returns, and by the "
        "Dividend Aristocrats concept popularized by S&P Dow Jones Indices. "
        "The strategy draws on both fixed-income principles and equity yield "
        "analysis to provide reliable cash flows."
    ),
    StrategyCategory.QUALITY: (
        "Quality investing was formalized by Robert Novy-Marx in his influential "
        "2013 paper 'The Other Side of Value', which demonstrated that gross "
        "profitability is a strong predictor of returns. The approach builds on "
        "earlier work by Joseph Piotroski (F-Score, 2000) and Joel Greenblatt's "
        "'Magic Formula' combining quality and value metrics. Warren Buffett's "
        "evolution from pure Graham-style value investing toward 'wonderful "
        "companies at fair prices' also embodies the quality philosophy. "
        "Fama and French added profitability as a factor in their Five-Factor "
        "Model (2015), providing academic validation."
    ),
    StrategyCategory.VOLATILITY: (
        "Volatility-based strategies emerged from the discovery of the 'low "
        "volatility anomaly' — the empirical finding that low-risk stocks tend "
        "to deliver higher risk-adjusted returns than high-risk stocks. This was "
        "first documented by Robert Haugen and James Heins in the 1970s and later "
        "confirmed by Baker, Bradley, and Wurgler (2011). The practical application "
        "gained momentum through products like the S&P 500 Low Volatility Index "
        "and minimum-variance portfolio research by Roger Clarke, Harindra de Silva, "
        "and Steven Thorley."
    ),
    StrategyCategory.ARBITRAGE: (
        "Arbitrage strategies have their intellectual roots in the efficient "
        "market hypothesis and the law of one price. Merger arbitrage was "
        "popularized by risk arbitrage pioneers like Ivan Boesky and later "
        "legitimized by firms such as D.E. Shaw and Renaissance Technologies. "
        "Statistical arbitrage emerged in the 1980s at Morgan Stanley's "
        "quantitative trading desk led by Nunzio Tartaglia. Convertible "
        "arbitrage and other relative-value strategies were developed by "
        "hedge fund pioneers including Edward Thorp, whose 1967 book "
        "'Beat the Market' introduced quantitative arbitrage to a wide audience."
    ),
    StrategyCategory.MACRO: (
        "Global macro investing was pioneered by figures like George Soros, "
        "whose Quantum Fund famously 'broke the Bank of England' in 1992. "
        "The approach draws on Keynesian economics, monetary policy analysis, "
        "and geopolitical assessment. Ray Dalio's Bridgewater Associates "
        "systematized the approach through frameworks like the 'All Weather' "
        "portfolio and economic machine models. Stanley Druckenmiller, Paul "
        "Tudor Jones, and Louis Bacon further shaped the discipline of using "
        "macroeconomic analysis to position across asset classes."
    ),
    StrategyCategory.QUANTITATIVE: (
        "Quantitative investing was pioneered by Ed Thorp and later transformed "
        "by Jim Simons and Renaissance Technologies, whose Medallion Fund "
        "achieved extraordinary returns using mathematical models. The field "
        "draws on academic finance (Markowitz's Modern Portfolio Theory, 1952), "
        "statistical learning, and signal processing. D.E. Shaw, Two Sigma, "
        "and Citadel further expanded quantitative methods into systematic "
        "trading. The 'factor zoo' research by Harvey, Liu, and Zhu (2016) "
        "brought rigorous statistical testing to the proliferation of "
        "quantitative strategies."
    ),
    StrategyCategory.EVENT_DRIVEN: (
        "Event-driven investing evolved from special situations analysis "
        "described by Benjamin Graham. Joel Greenblatt's 'You Can Be a Stock "
        "Market Genius' (1997) popularized spinoffs, mergers, and "
        "restructurings for individual investors. Activist investing, a subset "
        "of event-driven strategies, was shaped by Carl Icahn, Nelson Peltz, "
        "and Bill Ackman. Academic research by Mitchell and Pulvino (2001) "
        "documented the risk-return profile of merger arbitrage, while distressed "
        "debt investing was refined by Howard Marks at Oaktree Capital."
    ),
    StrategyCategory.ALTERNATIVE: (
        "Alternative investment strategies encompass approaches outside "
        "traditional stock and bond investing. David Swensen's management of "
        "the Yale Endowment pioneered institutional allocation to alternatives "
        "including private equity, real assets, and absolute-return strategies. "
        "The modern alternatives industry grew from the hedge fund innovations "
        "of Alfred Winslow Jones (1949), who created the first hedged equity "
        "fund. Managed futures and commodity trading advisors (CTAs) added "
        "trend-following and systematic approaches to the alternatives toolkit."
    ),
    StrategyCategory.MULTI_FACTOR: (
        "Multi-factor investing builds on the Capital Asset Pricing Model "
        "(CAPM) of Sharpe (1964) and its extensions. The Fama-French "
        "Three-Factor Model (1993) demonstrated that size and value factors "
        "explain returns beyond market beta. Carhart (1997) added momentum "
        "as a fourth factor. Fama and French expanded to five factors in 2015 "
        "by adding profitability and investment. AQR Capital Management, "
        "Dimensional Fund Advisors, and Research Affiliates have been "
        "instrumental in translating multi-factor research into investable "
        "products and portfolio construction techniques."
    ),
    StrategyCategory.SECTOR: (
        "Sector rotation strategies are rooted in business cycle analysis, "
        "drawing on the work of Wesley Mitchell at the National Bureau of "
        "Economic Research (founded 1920). Sam Stovall's 'Standard & Poor's "
        "Guide to Sector Investing' formalized the link between economic "
        "cycles and sector performance. Martin Pring's intermarket analysis "
        "and the research of Fidelity's sector fund team under Peter Lynch "
        "further developed sector-based investment frameworks. The Global "
        "Industry Classification Standard (GICS) by MSCI and S&P provides "
        "the modern taxonomy for sector analysis."
    ),
    StrategyCategory.THEMATIC: (
        "Thematic investing focuses on long-term structural trends reshaping "
        "the economy and society. The approach gained institutional credibility "
        "through ARK Invest (founded by Cathie Wood in 2014), which focused "
        "on disruptive innovation themes like genomics, AI, and autonomous "
        "vehicles. Earlier thematic approaches can be traced to Peter Drucker's "
        "work on megatrends and technological discontinuities. Academic support "
        "comes from Schumpeter's theory of creative destruction and Clayton "
        "Christensen's research on disruptive innovation."
    ),
    StrategyCategory.ESG: (
        "ESG (Environmental, Social, and Governance) investing evolved from "
        "the socially responsible investing (SRI) movement that began with "
        "religious groups avoiding 'sin stocks' in the 1960s. The term 'ESG' "
        "was coined in the 2004 UN Global Compact report 'Who Cares Wins'. "
        "The Principles for Responsible Investment (PRI), launched in 2006, "
        "formalized institutional commitment to ESG integration. Academic "
        "research by Friede, Busch, and Bassen (2015) meta-analyzed over "
        "2,000 studies, finding a positive relationship between ESG factors "
        "and financial performance in the majority of cases."
    ),
}


def main() -> None:
    db = SessionLocal()
    try:
        strategies = db.execute(select(InvestmentStrategy)).scalars().all()
        updated = 0
        for s in strategies:
            cat_val = s.category.value if s.category else None
            origin = ORIGINS.get(cat_val)
            if origin and not s.origin_paragraph:
                s.origin_paragraph = origin
                updated += 1
        db.commit()
        print(f"Updated {updated}/{len(strategies)} strategies with origin paragraphs.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
