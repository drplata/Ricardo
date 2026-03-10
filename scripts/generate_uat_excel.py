"""Generate UAT Test Cases Excel file for REQUIREMENTS_V8 (Phases I-N)."""

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

wb = openpyxl.Workbook()

# ── Styles ──────────────────────────────────────────────────────────────────
header_font = Font(name="Calibri", bold=True, size=11, color="FFFFFF")
header_fill = PatternFill(start_color="2F5496", end_color="2F5496", fill_type="solid")
section_font = Font(name="Calibri", bold=True, size=11)
section_fill = PatternFill(start_color="D6E4F0", end_color="D6E4F0", fill_type="solid")
pass_fill = PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid")
fail_fill = PatternFill(start_color="FFC7CE", end_color="FFC7CE", fill_type="solid")
blocked_fill = PatternFill(start_color="FFEB9C", end_color="FFEB9C", fill_type="solid")
wrap = Alignment(wrap_text=True, vertical="top")
thin_border = Border(
    left=Side(style="thin"),
    right=Side(style="thin"),
    top=Side(style="thin"),
    bottom=Side(style="thin"),
)

COLUMNS = [
    ("TC #", 8),
    ("Req ID", 10),
    ("Phase", 8),
    ("Category", 18),
    ("Test Case Title", 35),
    ("Preconditions", 30),
    ("Steps", 45),
    ("Expected Result", 35),
    ("Priority", 10),
    ("Status", 10),
    ("Tester", 12),
    ("Date Tested", 12),
    ("Notes / Defect ID", 25),
]

# ── Test case data ──────────────────────────────────────────────────────────
# Each tuple: (req_id, phase, category, title, preconditions, steps, expected, priority)

test_cases = [
    # ═══════════════════ Phase I — Multi-Asset Expansion ═══════════════════
    (
        "I.1.1",
        "I",
        "Data Provider Audit",
        "FMP endpoint coverage audit",
        "FMP API key configured; dev environment running",
        "1. Call FMP /stock/list\n2. Call FMP /etf/list\n3. Call FMP /cryptocurrency/list\n4. Call FMP /forex\n5. Document which return data vs 404/empty",
        "Documented list of supported/unsupported asset classes per FMP endpoint",
        "High",
    ),
    (
        "I.1.2",
        "I",
        "Data Provider Audit",
        "Polygon endpoint coverage audit",
        "Polygon API key configured",
        "1. Call Polygon ticker details for stock, ETF, crypto, forex\n2. Call OHLCV aggregates for each type\n3. Verify snapshot endpoints",
        "Documented coverage matrix for Polygon across all asset classes",
        "High",
    ),
    (
        "I.1.5",
        "I",
        "Data Provider Routing",
        "Asset-class-aware failover routing",
        "DataProviderRouter updated with asset_class parameter",
        "1. Request crypto data with FMP disabled\n2. Verify fallback to Polygon/Tiingo/yfinance\n3. Request stock data — should try FMP first\n4. Request forex — verify correct provider chain",
        "Each asset class follows its optimised failover chain; no incorrect provider is called",
        "High",
    ),
    (
        "I.2.2",
        "I",
        "Asset Valuation",
        "ETF valuation — NAV analysis",
        "ETF valuation model implemented; SPY ticker available",
        "1. Call valuation endpoint for SPY with model=etf\n2. Verify response includes: NAV, premium/discount, expense ratio, tracking error\n3. Attempt DCF on SPY — should be rejected",
        "ETF-specific metrics returned; DCF model correctly refused for ETF asset class",
        "High",
    ),
    (
        "I.2.3",
        "I",
        "Asset Valuation",
        "Crypto valuation — NVT and S2F models",
        "Crypto valuation models implemented; BTC data available",
        "1. Call valuation endpoint for BTC with model=crypto\n2. Verify NVT ratio, Stock-to-Flow, market cap vs FDV\n3. Attempt DCF on BTC — should return error\n4. Attempt DDM on BTC — should return error",
        "Crypto-specific valuation metrics returned; equity-only models (DCF, DDM) rejected for crypto",
        "High",
    ),
    (
        "I.2.7",
        "I",
        "Asset Valuation",
        "ValuationModelRegistry routing",
        "ValuationModelRegistry implemented; all asset classes configured",
        "1. Query registry for 'equity' → should return [DCF, DDM, Comps, RI, EPV]\n2. Query for 'crypto' → should return [NVT, S2F, Metcalfe]\n3. Query for 'etf' → should return [NAV, Expense, TrackingError]\n4. Request mismatched model → should get clear error",
        "Registry returns correct models per asset class; mismatches return descriptive error",
        "High",
    ),
    (
        "I.3.1",
        "I",
        "Crypto Production",
        "CryptoService uses real API data",
        "CryptoService wired to Polygon/yfinance",
        "1. GET /api/v1/crypto/market-overview\n2. Verify prices are real-time (not mock)\n3. Compare BTC price to known source\n4. Check 24h volume is realistic",
        "Crypto market data matches real prices within <1% of reference source",
        "High",
    ),
    # ═══════════════════ Phase J — Strategy Matching ═══════════════════
    (
        "J.1.1",
        "J",
        "Strategy Params",
        "Strategy parameters JSON schema",
        "Parameters column added to Strategy model",
        "1. Fetch a Value Investing strategy\n2. Verify parameters field contains: param_name, type, default, min, max, description\n3. Modify a parameter value via API\n4. Verify screening uses updated value",
        "Strategy parameters are readable, modifiable, and affect screening results",
        "High",
    ),
    (
        "J.1.4",
        "J",
        "Strategy Params",
        "Frontend parameter customisation UI",
        "Strategy detail page updated; strategy has parameters",
        "1. Navigate to strategy detail page\n2. Click 'Customise Parameters'\n3. Adjust P/E slider from 15 to 25\n4. Verify live preview updates screening count\n5. Save preset\n6. Reload — verify preset persists",
        "Sliders/dropdowns render correctly; live preview works; preset saves and loads",
        "High",
    ),
    (
        "J.2.1",
        "J",
        "Strategy Recommend",
        "Strategy recommendation endpoint",
        "POST /strategies/recommend implemented",
        "1. POST with: risk_tolerance=moderate, horizon=5y, goal=growth, capital=50000\n2. Verify response is ranked list with suitability scores\n3. Top result should match profile (growth, moderate risk)\n4. Test with extreme inputs (very_high risk, intraday horizon)",
        "Recommendations are relevant to profile; scores are 0-100; ranking makes sense",
        "High",
    ),
    (
        "J.3.1",
        "J",
        "AI Professor",
        "AI Professor shows ratio ranges",
        "AI Professor feature working; ratio_ranges data seeded",
        "1. Click AI Professor icon next to a P/E ratio display\n2. Verify explanation includes: definition, formula, AND typical ranges by sector\n3. Click on ROE explanation\n4. Verify it includes: 'Technology: 15-25%, Utilities: 8-12%' type ranges",
        "Every ratio explanation includes sector-specific typical value ranges, not just definitions",
        "High",
    ),
    (
        "J.3.3",
        "J",
        "AI Professor",
        "Ratio ranges reference data",
        "ratio_ranges seeded in DB or JSON",
        "1. Query ratio_ranges for P/E\n2. Verify ranges exist for at least 5 sectors\n3. Verify ranges include: low, median, high values\n4. Check all 13 required ratios have data",
        "All 13 ratios have sector-specific ranges with low/median/high values",
        "Medium",
    ),
    # ═══════════════════ Phase K — Chart Rework ═══════════════════
    (
        "K.1.1",
        "K",
        "Chart Mode",
        "Expert/Simple toggle exists on all chart pages",
        "Chart mode toggle implemented",
        "1. Navigate to /analysis page — verify toggle visible\n2. Navigate to /analytics/advanced — verify toggle\n3. Navigate to strategy detail — verify toggle\n4. Toggle to Simple mode → verify persists on page reload\n5. Toggle to Expert → verify persists",
        "Toggle visible on all chart pages; preference persists via localStorage/user prefs",
        "High",
    ),
    (
        "K.1.4",
        "K",
        "Chart Mode",
        "Technical indicators ONLY in Expert mode",
        "Chart mode toggle implemented; both modes render",
        "1. Set chart to Simple mode\n2. Verify: NO RSI panel, NO MACD panel, NO Bollinger Bands, NO pattern labels\n3. Switch to Expert mode\n4. Verify: indicator panels appear, pattern labels visible, drawing tools available",
        "Simple mode shows clean price chart only; Expert mode shows all technical analysis features",
        "High",
    ),
    (
        "K.2.1",
        "K",
        "Simple Charts",
        "Simple chart gradient area redesign",
        "Simple chart component redesigned",
        "1. View AAPL in Simple mode\n2. Verify gradient fill area chart renders\n3. Check green gradient for positive period\n4. Change to 1Y view where stock is down — verify red gradient\n5. Check typography and spacing",
        "Clean gradient area chart with green/red color coding based on period performance",
        "High",
    ),
    (
        "K.2.4",
        "K",
        "Simple Charts",
        "Mobile responsive charts",
        "Charts updated with responsive design",
        "1. Open chart on mobile viewport (375px)\n2. Verify chart fills width without horizontal scroll\n3. Pinch-to-zoom works\n4. Tooltip is readable on mobile\n5. Time range selector is tappable",
        "Charts render properly on mobile; touch gestures work; UI elements are usable",
        "High",
    ),
    (
        "K.3.1",
        "K",
        "Expert Charts",
        "TradingView Lightweight Charts evaluation",
        "lightweight-charts npm package installed (if chosen)",
        "1. Render AAPL candlestick with lightweight-charts\n2. Compare rendering speed with Recharts (1 year daily data)\n3. Verify crosshair, tooltip, volume histogram work\n4. Verify indicators can be overlaid",
        "Rendering < 200ms for 1Y daily data; better performance than Recharts for OHLCV",
        "High",
    ),
    (
        "K.3.3",
        "K",
        "Expert Charts",
        "Multi-timeframe candle intervals",
        "Backend OHLCV endpoint accepts interval parameter",
        "1. Request 1m candles — verify data\n2. Request 1h candles — verify aggregation\n3. Request 1D candles (existing) — verify unchanged\n4. Request 1W candles — verify weekly aggregation\n5. Switch intervals in Expert UI",
        "All timeframes return valid OHLCV data; frontend switches seamlessly",
        "Medium",
    ),
    # ═══════════════════ Phase L — Competitive ═══════════════════
    (
        "L.1.1",
        "L",
        "Feature Verification",
        "Tax-loss harvesting end-to-end",
        "Tax service operational; user has portfolio with losses",
        "1. Navigate to /tax page\n2. Verify harvesting opportunities show real positions\n3. Check 30-day wash sale tracking\n4. Verify replacement security suggestions\n5. Check year-end strategy section",
        "All TLH features work with real portfolio data; wash sale rules correctly enforced",
        "High",
    ),
    (
        "L.1.2",
        "L",
        "Feature Verification",
        "Portfolio rebalancing 3 modes",
        "Rebalancing configured; portfolio has drift",
        "1. Manual mode: verify drift shown, manual trade buttons work\n2. Semi-auto: verify approval queue, approve a trade\n3. Full-auto: verify risk warning, auto-execution\n4. Verify event triggers fire on news signal",
        "All 3 rebalancing modes work correctly end-to-end",
        "High",
    ),
    (
        "L.2.1",
        "L",
        "Community Extension",
        "Community strategy performance tracking",
        "At least 1 community strategy published",
        "1. Navigate to /strategies/community\n2. Verify each strategy shows since-published performance\n3. Check returns are calculated from paper trading sim\n4. Verify ranking by performance works",
        "Community strategies show real-time simulated performance metrics",
        "High",
    ),
    (
        "L.2.2",
        "L",
        "Community Extension",
        "Copy community strategy to portfolio",
        "User is logged in; community strategies exist",
        "1. Browse community strategies\n2. Click 'Copy Strategy' on a strategy\n3. Verify a custom strategy copy is created in user's account\n4. Verify parameters match the original\n5. Apply the copied strategy to a portfolio",
        "Strategy is cloned with correct parameters; user can apply it independently",
        "High",
    ),
    # ═══════════════════ Phase M — FE↔BE Alignment ═══════════════════
    (
        "M.1.1",
        "M",
        "FE↔BE Wiring",
        "Crypto page uses real data",
        "CryptoService wired to production APIs",
        "1. Navigate to /crypto\n2. Verify market overview shows real BTC/ETH prices\n3. Check 24h change is realistic\n4. Browse crypto assets — verify data loads",
        "All crypto page data is real, not mock. Prices match reference source within <1%",
        "High",
    ),
    (
        "M.2.1",
        "M",
        "FE↔BE Wiring",
        "Entry/exit zones on Expert chart",
        "Entry-exit endpoint exists; Expert chart updated",
        "1. Open analysis page in Expert mode\n2. Verify entry zones (green bands) appear on chart\n3. Verify exit zones (red bands) appear\n4. Check zones update when ticker changes",
        "Entry/exit zones render as visual markers on Expert chart view",
        "Medium",
    ),
    (
        "M.2.6",
        "M",
        "FE↔BE Wiring",
        "SEC EDGAR data on analysis page",
        "SEC EDGAR integration exists; analysis page updated",
        "1. Analyze AAPL\n2. Verify insider trading section shows recent Form 4 filings\n3. Verify institutional holdings shows 13F data\n4. Check data freshness (should be within last quarter)",
        "Insider trading and institutional holdings sections display real SEC data",
        "Medium",
    ),
    (
        "M.2.7",
        "M",
        "FE↔BE Wiring",
        "FRED economic indicators on dashboard",
        "FRED integration exists; dashboard/analysis updated",
        "1. Navigate to dashboard\n2. Verify macro indicators panel shows: Fed Funds Rate, CPI, GDP, Unemployment\n3. Click through to analysis page — verify economic context section",
        "Economic indicators display current FRED data with last-updated timestamps",
        "Medium",
    ),
    # ═══════════════════ Phase N — New Features ═══════════════════
    (
        "N.1.1",
        "N",
        "AI Chat",
        "POST /ai/chat conversational endpoint",
        "Chat endpoint implemented; AI service running",
        "1. POST /ai/chat with message='What is my portfolio performance?'\n2. Verify streaming response\n3. Send follow-up with same conversation_id\n4. Verify context is maintained\n5. Check conversation saved in DB",
        "Multi-turn conversation works; context is maintained; messages are persisted",
        "High",
    ),
    (
        "N.1.4",
        "N",
        "AI Chat",
        "Slide-out chat panel UI",
        "Chat endpoint working; frontend panel built",
        "1. Click floating chat button\n2. Verify slide-out panel opens on right side\n3. Type a question — verify streaming response renders\n4. Check markdown formatting in responses\n5. View conversation history\n6. Close and reopen — verify history persists",
        "Chat panel slides out smoothly; messages render with markdown; history persists",
        "High",
    ),
    (
        "N.1.7",
        "N",
        "AI Chat",
        "AI Professor and AI Chat coexist",
        "Both AI Professor and AI Chat implemented",
        "1. Click AI Professor icon on a ratio — verify modal explanation opens (one-shot)\n2. Open AI Chat panel — verify separate UI\n3. Use both in the same session — verify no conflicts\n4. Verify credit costs: Professor = existing cost, Chat = 5 credits/turn",
        "Both features work independently; no UI/UX conflicts; separate credit costs",
        "High",
    ),
    (
        "N.2.1",
        "N",
        "Community Trading",
        "Leader shares trade via messaging",
        "Leader has published strategy; trade completed",
        "1. Leader completes analysis of AAPL\n2. Click 'Share with Community'\n3. Verify formatted message generated with: ticker, action, allocation, rationale, deep-link\n4. Select WhatsApp — verify share dialog opens with pre-filled message\n5. Select Telegram — verify message posts to connected group",
        "Formatted signal message generated correctly; sharing works for each platform",
        "High",
    ),
    (
        "N.2.3",
        "N",
        "Community Trading",
        "Follower trades from deep-link",
        "Signal shared via messaging; follower has account",
        "1. Click deep-link from WhatsApp message\n2. Verify app opens/redirects to trade page\n3. Verify pre-filled: ticker=AAPL, action=buy, allocation=5%\n4. Input number of shares\n5. See impact preview → confirm → execute\n6. Verify trade recorded in signal_follows table",
        "Deep-link pre-fills order form; normal order flow (impact→confirm→execute) followed; tracked",
        "High",
    ),
    (
        "N.2.7",
        "N",
        "Community Trading",
        "Signal guardrails and disclaimers",
        "Community trading feature complete",
        "1. Verify every signal message includes disclaimer\n2. Verify follower must explicitly confirm each trade\n3. Verify no auto-execution from signals\n4. Attempt to share signal without published strategy — should be blocked\n5. Verify expired signals (>24h) cannot be traded",
        "All guardrails enforced; disclaimers present; no bypass possible",
        "High",
    ),
    (
        "N.3.1",
        "N",
        "Stress Testing",
        "Historical scenario replay",
        "Stress testing endpoint implemented; user has portfolio",
        "1. POST /analytics/stress-test with scenario='2008_financial_crisis'\n2. Verify response includes: projected P&L, max drawdown, recovery time\n3. Test with '2020_covid_crash'\n4. Test with '2022_rate_hikes'\n5. Verify results differ by portfolio composition",
        "Each scenario produces realistic stress metrics; different portfolios show different impact",
        "High",
    ),
    (
        "N.3.2",
        "N",
        "Stress Testing",
        "Custom scenario builder",
        "Custom scenario endpoint implemented",
        "1. Define scenario: market -30%, tech sector -50%, healthcare +10%\n2. Submit stress test\n3. Verify portfolio impact reflects sector weights\n4. Change inflation parameter — verify impact changes\n5. Save custom scenario for reuse",
        "Custom parameters correctly applied; sector-specific adjustments work; scenarios saveable",
        "High",
    ),
    (
        "N.3.6",
        "N",
        "Stress Testing",
        "Stress test performance < 5 seconds",
        "Stress test endpoint complete; 30-position portfolio",
        "1. Create portfolio with 30 positions\n2. Run historical scenario stress test\n3. Measure response time\n4. Run custom scenario stress test\n5. Measure response time\n6. Run Monte Carlo (10,000 paths) — should complete < 3s",
        "All stress tests complete within performance budgets (5s portfolio, 3s Monte Carlo)",
        "Medium",
    ),
    (
        "N.4.1",
        "N",
        "Architecture",
        "Valuation model unit tests with known-answers",
        "New valuation models implemented",
        "1. Run NVT model test with known BTC transaction volume → verify specific ratio\n2. Run S2F model test with known supply data → verify ratio within tolerance\n3. Run ETF NAV test with known holdings → verify NAV calculation\n4. Verify all models have at least 5 unit tests",
        "All new valuation models have known-answer tests that pass within defined tolerance",
        "High",
    ),
    (
        "N.4.2",
        "N",
        "Architecture",
        "Per-asset-class failover chain",
        "Asset-class failover configuration implemented",
        "1. Disable FMP — verify equity requests fall to Polygon\n2. Disable FMP — verify crypto requests fall to Polygon (different chain)\n3. Disable all except yfinance — verify fallback works for stocks\n4. Verify failover config is per-asset-class, not global",
        "Each asset class can have its own failover chain; all chains work independently",
        "High",
    ),
    (
        "N.4.5",
        "N",
        "Architecture",
        "Alembic migrations reversible",
        "New migrations created for all phases",
        "1. Run all new migrations: alembic upgrade head\n2. Verify all tables created\n3. Run downgrade: alembic downgrade -1 (for each)\n4. Verify each downgrade removes the correct tables/columns\n5. Re-upgrade to head — verify clean",
        "All migrations have working upgrade() and downgrade(); round-trip is clean",
        "High",
    ),
]

# ── Build the worksheet ─────────────────────────────────────────────────────
ws = wb.active
ws.title = "UAT Test Cases"

# Header row
for col_idx, (col_name, col_width) in enumerate(COLUMNS, 1):
    cell = ws.cell(row=1, column=col_idx, value=col_name)
    cell.font = header_font
    cell.fill = header_fill
    cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    cell.border = thin_border
    ws.column_dimensions[get_column_letter(col_idx)].width = col_width

# Freeze top row
ws.freeze_panes = "A2"

# Data rows
current_phase = None
row = 2
tc_num = 1

for req_id, phase, category, title, preconditions, steps, expected, priority in test_cases:
    # Section header when phase changes
    if phase != current_phase:
        current_phase = phase
        phase_names = {
            "I": "Phase I — Multi-Asset Expansion & Valuation Framework",
            "J": "Phase J — Intelligent Strategy Matching & Parametrisation",
            "K": "Phase K — Chart Rework (Expert & Simple)",
            "L": "Phase L — Competitive Feature Alignment",
            "M": "Phase M — Frontend ↔ Backend Alignment",
            "N": "Phase N — New Features",
        }
        for col_idx in range(1, len(COLUMNS) + 1):
            cell = ws.cell(
                row=row, column=col_idx, value=phase_names.get(phase, phase) if col_idx == 1 else ""
            )
            cell.font = section_font
            cell.fill = section_fill
            cell.border = thin_border
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=len(COLUMNS))
        ws.cell(row=row, column=1).value = phase_names.get(phase, phase)
        row += 1

    values = [
        f"TC-{tc_num:03d}",  # TC #
        req_id,  # Req ID
        phase,  # Phase
        category,  # Category
        title,  # Test Case Title
        preconditions,  # Preconditions
        steps,  # Steps
        expected,  # Expected Result
        priority,  # Priority
        "",  # Status (blank — to be filled by tester)
        "",  # Tester
        "",  # Date Tested
        "",  # Notes
    ]

    for col_idx, val in enumerate(values, 1):
        cell = ws.cell(row=row, column=col_idx, value=val)
        cell.alignment = wrap
        cell.border = thin_border

    # Priority coloring
    priority_cell = ws.cell(row=row, column=9)
    if priority == "High":
        priority_cell.fill = PatternFill(
            start_color="FFC7CE", end_color="FFC7CE", fill_type="solid"
        )
    elif priority == "Medium":
        priority_cell.fill = PatternFill(
            start_color="FFEB9C", end_color="FFEB9C", fill_type="solid"
        )

    tc_num += 1
    row += 1

# ── Add data validation for Status column ───────────────────────────────────
from openpyxl.worksheet.datavalidation import DataValidation

status_dv = DataValidation(
    type="list",
    formula1='"Pass,Fail,Blocked,Not Tested,In Progress"',
    allow_blank=True,
)
status_dv.error = "Please select a valid status"
status_dv.errorTitle = "Invalid Status"
ws.add_data_validation(status_dv)
status_dv.add(f"J2:J{row - 1}")

# ── Add priority validation ─────────────────────────────────────────────────
priority_dv = DataValidation(
    type="list",
    formula1='"High,Medium,Low"',
    allow_blank=True,
)
ws.add_data_validation(priority_dv)
priority_dv.add(f"I2:I{row - 1}")

# ── Add summary sheet ───────────────────────────────────────────────────────
ws2 = wb.create_sheet("Summary")
ws2.column_dimensions["A"].width = 50
ws2.column_dimensions["B"].width = 15

summary_data = [
    ("UAT Test Cases — REQUIREMENTS V8 (Phases I–N)", ""),
    ("", ""),
    ("Total Test Cases", len(test_cases)),
    ("High Priority", sum(1 for t in test_cases if t[7] == "High")),
    ("Medium Priority", sum(1 for t in test_cases if t[7] == "Medium")),
    ("Low Priority", sum(1 for t in test_cases if t[7] == "Low")),
    ("", ""),
    ("Phase I — Multi-Asset Expansion", sum(1 for t in test_cases if t[1] == "I")),
    ("Phase J — Strategy Matching", sum(1 for t in test_cases if t[1] == "J")),
    ("Phase K — Chart Rework", sum(1 for t in test_cases if t[1] == "K")),
    ("Phase L — Competitive", sum(1 for t in test_cases if t[1] == "L")),
    ("Phase M — FE↔BE Alignment", sum(1 for t in test_cases if t[1] == "M")),
    ("Phase N — New Features", sum(1 for t in test_cases if t[1] == "N")),
    ("", ""),
    ("Status Legend:", ""),
    ("Pass", "Test passed — feature works as expected"),
    ("Fail", "Test failed — defect logged"),
    ("Blocked", "Cannot test — dependency not ready"),
    ("Not Tested", "Not yet executed"),
    ("In Progress", "Currently being tested"),
]

for row_idx, (label, value) in enumerate(summary_data, 1):
    cell_a = ws2.cell(row=row_idx, column=1, value=label)
    cell_b = ws2.cell(row=row_idx, column=2, value=value)
    if row_idx == 1:
        cell_a.font = Font(name="Calibri", bold=True, size=14)
    elif label in ("Total Test Cases", "High Priority", "Medium Priority", "Low Priority"):
        cell_a.font = Font(name="Calibri", bold=True)
    elif label.startswith("Phase"):
        cell_a.font = Font(name="Calibri", bold=True)
        cell_a.fill = section_fill

# ── Save ────────────────────────────────────────────────────────────────────
output_path = (
    "/Users/ricardogarciagallego/Desktop/Investment app/robo-advisor/docs/UAT_TEST_CASES_V8.xlsx"
)
wb.save(output_path)
print(f"✅ Excel file created: {output_path}")
print(f"   {len(test_cases)} test cases across 6 phases")
