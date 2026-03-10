"""
Seed Strategy Book Recommendations

Populates strategy_book_recommendations with curated investment books
mapped to each strategy category.  Each category gets 2-3 highly rated
titles relevant to its philosophy.

Usage:
    python -m scripts.seed_book_recommendations
"""

import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.database.connection import get_db_session
from src.database.custom_strategy_models import StrategyBookRecommendation
from src.database.strategy_models import InvestmentStrategy, StrategyCategory

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

# ============================================================================
# Book catalogue — keyed by StrategyCategory
# Each entry: (title, author, description, amazon_asin)
# ============================================================================

BOOKS_BY_CATEGORY: dict[StrategyCategory, list[tuple[str, str, str, str]]] = {
    StrategyCategory.VALUE: [
        (
            "The Intelligent Investor",
            "Benjamin Graham",
            "The definitive guide to value investing. Graham's timeless principles "
            "on margin of safety and intrinsic value remain the foundation of the discipline.",
            "0060555661",
        ),
        (
            "Security Analysis",
            "Benjamin Graham & David Dodd",
            "The original textbook on fundamental analysis — a must for serious value "
            "investors who want to learn balance-sheet-driven stock selection.",
            "0071592539",
        ),
        (
            "The Little Book of Value Investing",
            "Christopher Browne",
            "An accessible introduction to buying stocks below their intrinsic value "
            "from a Tweedy, Browne portfolio manager.",
            "0470055898",
        ),
    ],
    StrategyCategory.GROWTH: [
        (
            "One Up on Wall Street",
            "Peter Lynch",
            "Fidelity legend Peter Lynch explains how everyday investors can find "
            "high-growth companies before Wall Street does.",
            "0743200403",
        ),
        (
            "Common Stocks and Uncommon Profits",
            "Philip Fisher",
            "Fisher's scuttlebutt method for identifying companies with outstanding "
            "growth prospects — a classic growth-investor's handbook.",
            "0471445509",
        ),
    ],
    StrategyCategory.MOMENTUM: [
        (
            "Stocks on the Move",
            "Andreas Clenow",
            "A systematic, quantitative approach to momentum investing with clear "
            "rules for trend-following in equities.",
            "1511466146",
        ),
        (
            "Dual Momentum Investing",
            "Gary Antonacci",
            "Combines relative-strength and absolute momentum to build a simple "
            "yet powerful trend-following strategy.",
            "0071849440",
        ),
    ],
    StrategyCategory.INCOME: [
        (
            "The Ultimate Dividend Playbook",
            "Josh Peters",
            "Morningstar's dividend strategist shows how to build a portfolio "
            "of reliable, growing income streams.",
            "0470099119",
        ),
        (
            "Get Rich with Dividends",
            "Marc Lichtenfeld",
            "A 10-10-10 system for earning double-digit returns from dividend stocks "
            "over the long term.",
            "1118217818",
        ),
    ],
    StrategyCategory.QUALITY: [
        (
            "Quality Investing",
            "Lawrence Cunningham, Torkell Eide & Patrick Hargreaves",
            "AKR Capital's framework for identifying high-quality companies with "
            "durable competitive advantages.",
            "0857195123",
        ),
        (
            "The Little Book That Still Beats the Market",
            "Joel Greenblatt",
            "The 'magic formula' combining high ROIC and low earnings yield — "
            "a quality-at-a-reasonable-price classic.",
            "0470624159",
        ),
    ],
    StrategyCategory.VOLATILITY: [
        (
            "The Missing Risk Premium",
            "Eric Falkenstein",
            "Why low-volatility stocks outperform — the empirical case for the "
            "low-vol anomaly and how to exploit it.",
            "1470110970",
        ),
        (
            "Your Complete Guide to Factor-Based Investing",
            "Andrew Berkin & Larry Swedroe",
            "Covers the low-volatility factor alongside value, momentum, and "
            "quality with accessible evidence-based analysis.",
            "0692783652",
        ),
    ],
    StrategyCategory.ARBITRAGE: [
        (
            "Merger Masters",
            "Kate Welling & Mario Gabelli",
            "Profiles the greatest merger-arbitrage investors and their "
            "strategies for capturing deal spreads.",
            "0231190476",
        ),
        (
            "The Complete Arbitrage Deskbook",
            "Stephane Reverre",
            "A practitioner's reference covering convertible, merger, index, "
            "and statistical arbitrage techniques.",
            "007135995X",
        ),
    ],
    StrategyCategory.MACRO: [
        (
            "Principles for Navigating Big Debt Crises",
            "Ray Dalio",
            "Bridgewater's founder analyses debt cycles across history, "
            "providing a macro investing playbook.",
            "1668009293",
        ),
        (
            "The Alchemy of Finance",
            "George Soros",
            "Soros's theory of reflexivity and his real-time Quantum Fund "
            "journal — essential reading for macro investors.",
            "0471445495",
        ),
    ],
    StrategyCategory.QUANTITATIVE: [
        (
            "Quantitative Value",
            "Wesley Gray & Tobias Carlisle",
            "A data-driven approach to value investing using quantitative "
            "screening, backtesting, and risk management.",
            "1118328078",
        ),
        (
            "Advances in Financial Machine Learning",
            "Marcos López de Prado",
            "Cutting-edge ML techniques applied to finance — from meta-labeling "
            "to feature importance in quant strategies.",
            "1119482089",
        ),
    ],
    StrategyCategory.EVENT_DRIVEN: [
        (
            "You Can Be a Stock Market Genius",
            "Joel Greenblatt",
            "How to profit from spinoffs, restructurings, mergers, and other "
            "special situations most investors overlook.",
            "0684840073",
        ),
        (
            "Event-Driven Trading with Options",
            "Andrew Keene",
            "Strategies for trading around earnings, FDA decisions, and other "
            "binary events using options.",
            "1118738918",
        ),
    ],
    StrategyCategory.ALTERNATIVE: [
        (
            "Alternative Investments",
            "CAIA Association",
            "The comprehensive reference for alternative asset classes "
            "including hedge funds, private equity, and real assets.",
            "1119604141",
        ),
        (
            "Hedge Fund Market Wizards",
            "Jack Schwager",
            "In-depth interviews with fifteen of the most successful "
            "hedge fund traders and their unconventional strategies.",
            "1118273044",
        ),
    ],
    StrategyCategory.MULTI_FACTOR: [
        (
            "Expected Returns",
            "Antti Ilmanen",
            "AQR's encyclopaedic guide to the risk premia that drive returns "
            "across asset classes and factor strategies.",
            "1119990726",
        ),
        (
            "Efficiently Inefficient",
            "Lasse Heje Pedersen",
            "How smart money exploits factor premiums — a bridge between "
            "academic finance and hedge fund practice.",
            "0691166196",
        ),
    ],
    StrategyCategory.SECTOR: [
        (
            "The Wall Street Journal Guide to Investing",
            "Dave Kansas",
            "A sector-by-sector overview of how to analyse and invest in "
            "different parts of the economy.",
            "0307236137",
        ),
        (
            "Sector Investing",
            "Sam Stovall",
            "S&P's chief strategist explains sector rotation, seasonal "
            "patterns, and how to tilt portfolios by industry.",
            "0070522448",
        ),
    ],
    StrategyCategory.THEMATIC: [
        (
            "The Fourth Industrial Revolution",
            "Klaus Schwab",
            "World Economic Forum founder's vision of AI, biotech, and "
            "clean energy — key themes for thematic investors.",
            "1524758868",
        ),
        (
            "The Singularity Is Nearer",
            "Ray Kurzweil",
            "A detailed projection of technological trends that underpin "
            "disruptive-technology thematic strategies.",
            "0399562761",
        ),
    ],
    StrategyCategory.ESG: [
        (
            "Sustainable Investing",
            "Herman Bril, Georg Kell & Andreas Rasche",
            "A practical guide to integrating ESG factors into investment "
            "analysis and portfolio construction.",
            "0367367602",
        ),
        (
            "The Responsible Investor Handbook",
            "Thomas Croft & Annie Malhotra",
            "How institutional and retail investors can align portfolios "
            "with social and environmental goals without sacrificing returns.",
            "1906093768",
        ),
    ],
}

AMAZON_AFFILIATE_TAG = "stratinvest-20"  # Placeholder — replace with real tag


def _build_affiliate_url(asin: str) -> str:
    """Build Amazon affiliate link from ASIN."""
    return f"https://www.amazon.com/dp/{asin}?tag={AMAZON_AFFILIATE_TAG}"


def _build_cover_url(asin: str) -> str:
    """Build Amazon product image URL from ASIN."""
    return f"https://images-na.ssl-images-amazon.com/images/P/{asin}.01._SCLZZZZZZZ_.jpg"


# ============================================================================
# Seed function
# ============================================================================


def seed_book_recommendations() -> None:
    """
    For every active investment_strategy, insert book recommendations
    based on the strategy's category.  Idempotent (checks existing rows).
    """
    with get_db_session() as db:
        # Get existing recommendations to avoid duplicates
        existing = {
            (r.strategy_id, r.strategy_type, r.display_order)
            for r in db.query(
                StrategyBookRecommendation.strategy_id,
                StrategyBookRecommendation.strategy_type,
                StrategyBookRecommendation.display_order,
            ).all()
        }

        strategies = db.query(InvestmentStrategy).filter_by(is_active=True).all()
        created = 0

        for strat in strategies:
            books = BOOKS_BY_CATEGORY.get(strat.category, [])
            for idx, (title, author, description, asin) in enumerate(books, start=1):
                key = (strat.id, "system", idx)
                if key in existing:
                    continue
                db.add(
                    StrategyBookRecommendation(
                        strategy_id=strat.id,
                        strategy_type="system",
                        title=title,
                        author=author,
                        description=description,
                        cover_image_url=_build_cover_url(asin),
                        amazon_affiliate_url=_build_affiliate_url(asin),
                        amazon_asin=asin,
                        display_order=idx,
                        is_active=True,
                    )
                )
                created += 1

        db.commit()
        logger.info(
            "strategy_book_recommendations: %d created across %d strategies",
            created,
            len(strategies),
        )
        logger.info("✅ Book recommendations seeded successfully")


if __name__ == "__main__":
    seed_book_recommendations()
