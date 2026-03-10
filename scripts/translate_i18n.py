#!/usr/bin/env python3
"""
LLM-powered i18n translation pipeline using Gemini Flash.

Translates the English reference locale (en.json) into target locales
(es, fr, de, pt) using Google Gemini 2.0 Flash — the cheapest available
LLM in the provider chain.

Each section of the UI is translated with domain context so the LLM
knows the app is an AI-powered investment platform and where each string
appears (navigation, billing, trading, etc.).

Usage:
    # Translate all missing keys for all locales
    python scripts/translate_i18n.py

    # Full refresh of a specific locale
    python scripts/translate_i18n.py --locale de --force

    # Translate only one section
    python scripts/translate_i18n.py --locale fr --section billing

    # Dry run (show what would change without writing)
    python scripts/translate_i18n.py --dry-run

    # Also seed results into the DB translations table
    python scripts/translate_i18n.py --seed-db
"""

import argparse
import json
import logging
import os
import sys
import time
from pathlib import Path

import httpx

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT))

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

I18N_DIR = _ROOT / "frontend" / "src" / "lib" / "i18n"
LOCALES = ("es", "fr", "de", "pt")
GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
GEMINI_MODEL = "gemini-2.0-flash"

# ── Language labels for prompts ─────────────────────────────────────────
LANGUAGE_NAMES = {
    "es": "Spanish (Latin American)",
    "fr": "French (France)",
    "de": "German (Germany)",
    "pt": "Portuguese (Brazil)",
}

# ── Section-level context for better translations ────────────────────────
SECTION_CONTEXT = {
    "common": "Shared UI elements: buttons, labels, form controls used across the entire platform.",
    "landing": "Public marketing landing page: hero section, feature highlights, CTAs for the investment platform.",
    "dashboard": "Authenticated user dashboard: portfolio overview, market indices, sector performance widgets.",
    "strategies": "Investment strategy listing page: strategy cards with financial metrics (Sharpe ratio, volatility, drawdown).",
    "strategy_create": "Custom strategy creation wizard: step-by-step form for building personalized investment strategies.",
    "community": "Community strategies section: user-published strategies, ratings, cloning, reviews.",
    "leaderboard": "Strategy leaderboard: rankings by returns, risk-adjusted performance, copies.",
    "portfolio_settings": "Portfolio configuration: DRIP (dividend reinvestment), recurring investments, frequencies.",
    "portfolios": "Portfolio management: positions, risk metrics (VaR, CVaR, Sharpe, Sortino, Treynor ratios).",
    "trading": "Trading page: order placement (buy/sell, market/limit orders), order summaries.",
    "billing": "Billing & subscription management: plan selection, credit balance, invoices, usage history.",
    "analysis": "Stock analysis page: valuation models, financial ratios, technical indicators, AI committee.",
    "auth": "Authentication flows: login, registration, 2FA, password requirements, account creation.",
    "forgot_password": "Password reset flow: email verification, reset instructions.",
    "reset_password": "New password creation: requirements checklist, confirmation, success/error states.",
    "verify_email": "Email verification page: success, failure, token validation, redirects.",
    "pricing_page": "Public pricing page: plan comparison, FAQ, call-to-action.",
    "features_page": "Public features page: platform capabilities showcase, feature descriptions.",
    "support_page": "Support & help center: FAQ, email support, bug reporting, contact information.",
    "ai_professor": "AI-powered investment education: explanations, caching, credit usage.",
    "settings": "User settings page: language selector, theme toggle (dark/light/system).",
    "nav": "Navigation sidebar and header: page names, section group labels.",
    "broker": "Broker connections: brokerage account linking, sync status, authorization flows.",
    "watchlist": "Stock watchlist: tracked symbols, price alerts, market data columns.",
    "admin": "Admin panel: user management, system health, revenue metrics, audit logs.",
    "news": "Market news & signals: AI-curated news, sentiment analysis, trading signals.",
    "learn": "Learning center: educational content, glossary, tutorials, difficulty levels.",
    "options_page": "Options trading: chain display, Greeks (Delta, Gamma, Theta, Vega), strategy builder.",
    "crypto": "Cryptocurrency tracking: market cap, volume, DeFi metrics, on-chain analysis.",
    "tax": "Tax center: tax-loss harvesting, wash sales, realized/unrealized gains, tax lots.",
    "strategy_explorer": "Strategy explorer: AI-powered strategy discovery, backtesting, risk tolerance matching.",
    "advanced_analytics": "Advanced charting: technical indicators, support/resistance, pattern detection, drawing tools.",
    "strategy_finder": "Strategy matching wizard: questionnaire-based strategy recommendations.",
    "strategy_params": "Strategy parameter tuning: configurable parameters, presets, backtest integration.",
    "chart_mode": "Chart mode toggle: simple (area chart) vs expert (candlestick with indicators).",
    "entry_exit_zones": "Entry & exit zones: trade zones with stop loss, risk/reward, confidence levels.",
    "macro": "Macroeconomic indicators: recession probability, FRED economic data.",
    "insider": "Insider trading data: insider buying/selling, SEC filings, transaction history.",
    "guided_wizard": "Guided portfolio creation wizard: risk questionnaire, goal selection, strategy recommendation, review & confirm.",
    "positions": "Position management page: individual stock positions, sorting, gain/loss tracking, bundling into portfolios.",
    "rl_lab": "Reinforcement learning lab: train RL portfolio optimization models, view metrics, deploy to portfolios.",
}

APP_CONTEXT = """\
Strategy Investor is an AI-powered investment analysis platform. \
Users manage stock portfolios, analyze markets with AI agents, \
trade options, track crypto, optimize taxes, and learn about investing. \
The platform has both free and paid tiers with a credit system. \
The audience ranges from beginner retail investors to advanced traders.\
"""


def load_json(path: Path) -> dict:
    """Load a JSON file and return parsed dict."""
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_json(path: Path, data: dict) -> None:
    """Write a dict to a JSON file with consistent formatting."""
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


def call_gemini(api_key: str, prompt: str, max_retries: int = 3) -> str | None:
    """Call Gemini Flash and return the text response."""
    url = f"{GEMINI_BASE_URL}/models/{GEMINI_MODEL}:generateContent"

    payload = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "maxOutputTokens": 8192,
            "temperature": 0.1,
            "responseMimeType": "application/json",
        },
    }

    for attempt in range(max_retries):
        try:
            with httpx.Client(timeout=60) as client:
                response = client.post(
                    url,
                    json=payload,
                    headers={"x-goog-api-key": api_key},
                )
                response.raise_for_status()

            data = response.json()
            candidates = data.get("candidates", [])
            if not candidates:
                logger.warning("No candidates in Gemini response")
                return None

            content_parts = candidates[0].get("content", {}).get("parts", [])
            text = "".join(p.get("text", "") for p in content_parts)

            usage = data.get("usageMetadata", {})
            logger.debug(
                "  Tokens: %d in / %d out",
                usage.get("promptTokenCount", 0),
                usage.get("candidatesTokenCount", 0),
            )
            return text

        except httpx.HTTPStatusError as e:
            if e.response.status_code == 429:
                wait = 2 ** (attempt + 1)
                logger.warning("Rate limited, waiting %ds...", wait)
                time.sleep(wait)
                continue
            logger.error("Gemini HTTP error: %s", e)
            return None
        except Exception as e:
            logger.error("Gemini request failed: %s", e)
            if attempt < max_retries - 1:
                time.sleep(1)
                continue
            return None

    return None


def build_translation_prompt(
    section: str,
    en_strings: dict[str, str],
    target_lang: str,
    existing: dict[str, str] | None = None,
) -> str:
    """Build a contextual translation prompt for a section."""
    lang_name = LANGUAGE_NAMES.get(target_lang, target_lang)
    section_desc = SECTION_CONTEXT.get(section, f"UI section: {section}")

    # Determine which keys need translation
    if existing:
        missing = {k: v for k, v in en_strings.items() if k not in existing}
        if not missing:
            return ""  # Nothing to translate
        source = missing
        mode = "missing keys only"
    else:
        source = en_strings
        mode = "full section"

    prompt = f"""\
You are a professional translator for a fintech application.

## App Context
{APP_CONTEXT}

## Section: "{section}"
{section_desc}

## Task
Translate the following English UI strings into {lang_name} ({mode}).

## Rules
1. Return ONLY a valid JSON object mapping the same keys to translated values.
2. Keep financial/technical terms that are universally used in the target language \
(e.g., "Sharpe", "VaR", "CVaR", "DeFi", "Delta", "Gamma", "Theta", "Vega", \
"Fibonacci", "DRIP", "Stop Loss" may stay in English if that's standard).
3. Preserve placeholder syntax exactly: {{count}}, {{author}}, {{email}}, {{ticker}}, \
{{seconds}} must appear unchanged in the translation.
4. Match the tone: concise, professional, investor-friendly.
5. For buttons/actions, use the imperative form natural to {lang_name}.
6. Do NOT translate brand names ("Strategy Investor", "Claude", "Grok").
7. Use proper typographic characters for the target language \
(e.g., « » for French quotes, ¡/¿ for Spanish).

## Source strings (English)
```json
{json.dumps(source, ensure_ascii=False, indent=2)}
```

Return the JSON object with the translated values only (no markdown fences, no explanation).\
"""
    return prompt


def translate_section(
    api_key: str,
    section: str,
    en_strings: dict[str, str],
    target_locale: str,
    existing: dict[str, str] | None = None,
) -> dict[str, str]:
    """Translate a single section using Gemini Flash."""
    prompt = build_translation_prompt(section, en_strings, target_locale, existing)
    if not prompt:
        logger.info("  [%s] %s: all keys present, skipping", target_locale, section)
        return {}

    key_count = (
        len(en_strings)
        if existing is None
        else len({k for k in en_strings if k not in (existing or {})})
    )
    logger.info("  [%s] %s: translating %d keys...", target_locale, section, key_count)

    raw = call_gemini(api_key, prompt)
    if not raw:
        logger.error("  [%s] %s: Gemini returned empty response", target_locale, section)
        return {}

    try:
        translated = json.loads(raw)
        if not isinstance(translated, dict):
            logger.error("  [%s] %s: response is not a JSON object", target_locale, section)
            return {}
        return translated
    except json.JSONDecodeError as e:
        logger.error("  [%s] %s: invalid JSON from Gemini: %s", target_locale, section, e)
        # Try to extract JSON from markdown fences
        if "```json" in raw:
            try:
                json_str = raw.split("```json")[1].split("```")[0].strip()
                return json.loads(json_str)
            except Exception:
                pass
        return {}


def merge_translations(
    en_nested: dict,
    existing_nested: dict,
    translations: dict[str, dict[str, str]],
) -> dict:
    """Merge translated sections into the existing nested structure."""
    result = json.loads(json.dumps(existing_nested))  # deep copy

    for section, translated_keys in translations.items():
        if section not in result:
            result[section] = {}
        for key, value in translated_keys.items():
            result[section][key] = value

    # Ensure all sections from EN exist in result (preserve order)
    ordered = {}
    for section in en_nested:
        if section in result:
            # Preserve key order from EN
            ordered_section = {}
            for key in en_nested[section]:
                if key in result[section]:
                    ordered_section[key] = result[section][key]
                else:
                    ordered_section[key] = en_nested[section][key]  # fallback to EN
            ordered[section] = ordered_section
        else:
            ordered[section] = en_nested[section]  # fallback entire section

    return ordered


def seed_to_db(locale: str, flat_translations: dict[str, str]) -> None:
    """Upsert translations into the database translations table."""
    try:
        from src.database.connection import SessionLocal
        from src.database.i18n_models import Translation

        db = SessionLocal()
        try:
            existing_keys = {
                row.key
                for row in db.query(Translation.key).filter(Translation.locale == locale).all()
            }

            inserted = 0
            updated = 0
            for key, value in flat_translations.items():
                if key in existing_keys:
                    db.query(Translation).filter(
                        Translation.locale == locale,
                        Translation.key == key,
                    ).update({"value": value, "is_reviewed": False})
                    updated += 1
                else:
                    db.add(
                        Translation(
                            locale=locale,
                            key=key,
                            value=value,
                            is_reviewed=False,  # AI-generated = not reviewed
                        )
                    )
                    inserted += 1

            db.commit()
            logger.info("  [%s] DB: +%d inserted, %d updated", locale, inserted, updated)
        finally:
            db.close()
    except Exception as e:
        logger.warning("  [%s] DB seed skipped: %s", locale, e)


def flatten(obj: dict, prefix: str = "") -> dict[str, str]:
    """Flatten nested dict to dot-notation keys."""
    items: dict[str, str] = {}
    for k, v in obj.items():
        full_key = f"{prefix}.{k}" if prefix else k
        if isinstance(v, dict):
            items.update(flatten(v, full_key))
        else:
            items[full_key] = str(v)
    return items


def _resolve_api_key() -> str:
    """Resolve Gemini API key from environment or .env file."""
    api_key = os.environ.get("GEMINI_API_KEY", "")
    if not api_key:
        env_file = _ROOT / ".env"
        if env_file.exists():
            for line in env_file.read_text().splitlines():
                if line.startswith("GEMINI_API_KEY="):
                    api_key = line.split("=", 1)[1].strip().strip("\"'")
                    break
    return api_key


def _translate_locale(
    api_key: str,
    locale: str,
    en_nested: dict,
    target_sections: list[str],
    force: bool,
) -> tuple[dict[str, dict[str, str]], int]:
    """Translate all sections for a single locale. Returns (translations, count)."""
    locale_path = I18N_DIR / f"{locale}.json"
    existing_nested = load_json(locale_path) if locale_path.exists() else {}

    all_translations: dict[str, dict[str, str]] = {}
    locale_count = 0

    for section in target_sections:
        if section not in en_nested:
            logger.warning("Section '%s' not found in en.json, skipping", section)
            continue

        en_section = en_nested[section]
        existing_section = existing_nested.get(section, {}) if not force else None
        translated = translate_section(api_key, section, en_section, locale, existing_section)

        if translated:
            all_translations[section] = translated
            locale_count += len(translated)
            time.sleep(0.5)  # Rate-limit delay

    return all_translations, locale_count


def run(
    locales: list[str],
    sections: list[str] | None,
    force: bool,
    dry_run: bool,
    seed_db: bool,
) -> None:
    """Main translation pipeline."""
    api_key = _resolve_api_key()
    if not api_key:
        logger.error("GEMINI_API_KEY not set. Set it in environment or .env file.")
        sys.exit(1)

    en_path = I18N_DIR / "en.json"
    if not en_path.exists():
        logger.error("English reference file not found: %s", en_path)
        sys.exit(1)

    en_nested = load_json(en_path)
    target_sections = sections or list(en_nested.keys())
    total_keys = sum(len(v) for v in en_nested.values())
    logger.info("Reference: %d sections, %d keys", len(en_nested), total_keys)

    total_translated = 0
    total_skipped = 0

    for locale in locales:
        logger.info("\n═══ Translating to %s ═══", LANGUAGE_NAMES.get(locale, locale))
        locale_path = I18N_DIR / f"{locale}.json"
        existing_nested = load_json(locale_path) if locale_path.exists() else {}

        all_translations, locale_count = _translate_locale(
            api_key, locale, en_nested, target_sections, force
        )

        if not all_translations:
            logger.info("  [%s] No new translations needed", locale)
            total_skipped += 1
            continue

        merged = merge_translations(en_nested, existing_nested, all_translations)

        if dry_run:
            logger.info("  [%s] DRY RUN: would write %d keys", locale, locale_count)
        else:
            save_json(locale_path, merged)
            logger.info("  [%s] Wrote %d keys to %s", locale, locale_count, locale_path.name)
            if seed_db:
                seed_to_db(locale, flatten(merged))

        total_translated += locale_count

    logger.info(
        "\n✓ Done! Translated %d keys, %d locales skipped",
        total_translated,
        total_skipped,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="LLM-powered i18n translation using Gemini Flash")
    parser.add_argument(
        "--locale",
        choices=LOCALES,
        action="append",
        help="Target locale(s). Default: all non-English locales.",
    )
    parser.add_argument(
        "--section",
        action="append",
        help="Translate specific section(s) only (e.g., --section billing --section trading).",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Retranslate ALL keys, even those that already exist.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be translated without writing files.",
    )
    parser.add_argument(
        "--seed-db",
        action="store_true",
        help="Also upsert translations into the DB translations table.",
    )
    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="Enable debug logging.",
    )
    args = parser.parse_args()

    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    target_locales = args.locale or list(LOCALES)
    run(
        locales=target_locales,
        sections=args.section,
        force=args.force,
        dry_run=args.dry_run,
        seed_db=args.seed_db,
    )
