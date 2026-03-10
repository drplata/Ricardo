"""
Report Generation Service

Generate various reports in multiple formats:
- Portfolio performance reports
- Tax reports
- Trading activity summaries
- Analysis reports

Supports: PDF, HTML, Excel
"""

import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Any

from sqlalchemy.orm import Session, selectinload

logger = logging.getLogger(__name__)


# =============================================================================
# ENUMS AND MODELS
# =============================================================================


class ReportType(StrEnum):
    """Types of available reports."""

    PORTFOLIO_SUMMARY = "portfolio_summary"
    PERFORMANCE = "performance"
    TAX_REPORT = "tax_report"
    TRADING_ACTIVITY = "trading_activity"
    HOLDINGS = "holdings"
    ANALYSIS = "analysis"
    RISK = "risk"


class ReportFormat(StrEnum):
    """Output formats for reports."""

    PDF = "pdf"
    HTML = "html"
    EXCEL = "excel"
    JSON = "json"


@dataclass
class ReportConfig:
    """Configuration for a report."""

    report_type: ReportType
    format: ReportFormat = ReportFormat.PDF
    start_date: datetime | None = None
    end_date: datetime | None = None
    portfolio_id: str | None = None
    include_charts: bool = True
    include_details: bool = True

    def __post_init__(self):
        if self.end_date is None:
            self.end_date = datetime.now(UTC)
        if self.start_date is None:
            self.start_date = self.end_date - timedelta(days=365)


@dataclass
class ReportJob:
    """A report generation job."""

    job_id: str
    user_id: str
    config: ReportConfig
    status: str = "pending"  # pending, processing, completed, failed
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    completed_at: datetime | None = None
    file_path: str | None = None
    file_size: int | None = None
    error: str | None = None

    def to_dict(self) -> dict:
        return {
            "job_id": self.job_id,
            "user_id": self.user_id,
            "report_type": self.config.report_type.value,
            "format": self.config.format.value,
            "status": self.status,
            "created_at": self.created_at.isoformat(),
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "file_size": self.file_size,
            "error": self.error,
        }


# =============================================================================
# REPORT DATA GATHERERS
# =============================================================================


class ReportDataGatherer:
    """Gathers data needed for various report types from the database."""

    def get_portfolio_summary(
        self,
        user_id: str,
        db: Session,
        portfolio_id: str | None = None,
    ) -> dict[str, Any]:
        """Gather portfolio summary data from the database for a specific user."""
        from src.database.models import UserPortfolio

        uid = int(user_id)
        # Eager-load investments to avoid N+1 queries (one per portfolio)
        query = (
            db.query(UserPortfolio)
            .options(selectinload(UserPortfolio.investments))
            .filter(
                UserPortfolio.user_id == uid,
                UserPortfolio.is_active.is_(True),
            )
        )
        if portfolio_id:
            try:
                query = query.filter(UserPortfolio.id == int(portfolio_id))
            except (ValueError, TypeError):
                logger.warning(f"Invalid portfolio_id filter: {portfolio_id!r}")

        portfolios = query.all()
        portfolio_list = []
        for port in portfolios:
            # Use the eagerly-loaded relationship, filtering soft-deleted in Python
            holdings = [inv for inv in port.investments if not inv.is_deleted]
            total_value = sum(float(inv.current_value or 0) for inv in holdings)
            total_cost = sum(
                float(inv.quantity or 0) * float(inv.purchase_price or 0) for inv in holdings
            )
            total_gain = total_value - total_cost
            total_gain_pct = (total_gain / total_cost * 100) if total_cost > 0 else 0.0
            positions = []
            for inv in holdings:
                cost_basis = float(inv.quantity or 0) * float(inv.purchase_price or 0)
                mkt_val = float(inv.current_value or 0)
                gain = mkt_val - cost_basis
                gain_pct = (gain / cost_basis * 100) if cost_basis > 0 else 0.0
                weight = (mkt_val / total_value * 100) if total_value > 0 else 0.0
                positions.append(
                    {
                        "symbol": inv.ticker,
                        "company_name": inv.company_name,
                        "shares": float(inv.quantity or 0),
                        "current_price": float(inv.current_price or 0),
                        "market_value": mkt_val,
                        "cost_basis": cost_basis,
                        "gain": gain,
                        "gain_pct": round(gain_pct, 2),
                        "weight": round(weight, 2),
                        "purchase_date": inv.purchase_date.isoformat()
                        if inv.purchase_date
                        else None,
                    }
                )
            portfolio_list.append(
                {
                    "portfolio_id": str(port.id),
                    "name": port.portfolio_name,
                    "total_value": total_value,
                    "total_cost": total_cost,
                    "total_gain": total_gain,
                    "total_gain_pct": round(total_gain_pct, 2),
                    "positions": positions,
                }
            )

        return {
            "user_id": user_id,
            "generated_at": datetime.now(UTC).isoformat(),
            "portfolios": portfolio_list,
        }

    def get_performance_data(
        self,
        user_id: str,
        db: Session,
        portfolio_id: str | None = None,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
    ) -> dict[str, Any]:
        """Gather performance data from the DB for a specific user."""
        from sqlalchemy import func

        from src.database.models import Investment, UserPortfolio

        uid = int(user_id)
        port_query = db.query(UserPortfolio).filter(
            UserPortfolio.user_id == uid,
            UserPortfolio.is_active.is_(True),
        )
        if portfolio_id:
            try:
                port_query = port_query.filter(UserPortfolio.id == int(portfolio_id))
            except (ValueError, TypeError):
                pass

        portfolios = port_query.all()
        portfolio_ids = [p.id for p in portfolios]

        total_cost = 0.0
        total_value = 0.0
        if portfolio_ids:
            inv_q = db.query(
                func.sum(Investment.quantity * Investment.purchase_price),
                func.sum(Investment.current_value),
            ).filter(
                Investment.portfolio_id.in_(portfolio_ids),
                Investment.is_deleted.is_(False),
            )
            if start_date:
                inv_q = inv_q.filter(Investment.purchase_date >= start_date.date())
            if end_date:
                inv_q = inv_q.filter(Investment.purchase_date <= end_date.date())
            row = inv_q.one_or_none()
            total_cost = float(row[0] or 0) if row else 0.0
            total_value = float(row[1] or 0) if row else 0.0

        total_return_pct = (
            ((total_value - total_cost) / total_cost * 100) if total_cost > 0 else 0.0
        )
        return {
            "period": {
                "start": start_date.isoformat() if start_date else None,
                "end": end_date.isoformat() if end_date else None,
            },
            "returns": {
                "total_return": round(total_return_pct, 2),
                "total_cost": total_cost,
                "total_value": total_value,
                "net_gain": round(total_value - total_cost, 2),
            },
            "portfolios_included": len(portfolios),
        }

    def get_tax_data(
        self,
        user_id: str,
        db: Session,
        tax_year: int,
    ) -> dict[str, Any]:
        """Gather tax-related data (realized gains/losses) from the DB."""
        from src.database.models import Order, OrderSide, OrderStatus

        uid = int(user_id)
        year_start = datetime(tax_year, 1, 1, tzinfo=UTC)
        year_end = datetime(tax_year, 12, 31, 23, 59, 59, tzinfo=UTC)

        sell_orders = (
            db.query(Order)
            .filter(
                Order.user_id == uid,
                Order.side == OrderSide.sell,
                Order.status == OrderStatus.filled,
                Order.is_deleted.is_(False),
                Order.executed_at >= year_start,
                Order.executed_at <= year_end,
            )
            .order_by(Order.executed_at)
            .all()
        )

        transactions = []
        total_proceeds = 0.0
        for order in sell_orders:
            proceeds = float(order.filled_quantity or 0) * float(order.filled_price or 0)
            total_proceeds += proceeds
            transactions.append(
                {
                    "date": order.executed_at.date().isoformat() if order.executed_at else None,
                    "symbol": order.symbol,
                    "action": "sell",
                    "shares": float(order.filled_quantity or 0),
                    "proceeds": round(proceeds, 2),
                    "order_id": order.id,
                    "is_paper": order.is_paper,
                }
            )

        return {
            "tax_year": tax_year,
            "total_sell_proceeds": round(total_proceeds, 2),
            "transaction_count": len(transactions),
            "transactions": transactions,
            "note": "Cost basis calculation requires purchase records. "
            "Consult a tax professional for accurate gain/loss figures.",
        }

    def get_trading_activity(
        self,
        user_id: str,
        db: Session,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
    ) -> dict[str, Any]:
        """Gather trading activity from the orders table for a specific user."""

        from src.database.models import Order, OrderSide, OrderStatus

        uid = int(user_id)
        query = db.query(Order).filter(
            Order.user_id == uid,
            Order.is_deleted.is_(False),
        )
        if start_date:
            query = query.filter(Order.created_at >= start_date)
        if end_date:
            query = query.filter(Order.created_at <= end_date)

        orders = query.order_by(Order.created_at.desc()).limit(200).all()

        buy_count = sum(1 for o in orders if o.side == OrderSide.buy)
        sell_count = sum(1 for o in orders if o.side == OrderSide.sell)
        total_volume = sum(
            float(o.filled_quantity or 0) * float(o.filled_price or o.limit_price or 0)
            for o in orders
            if o.status == OrderStatus.filled
        )

        trades = []
        for o in orders[:50]:
            price = float(o.filled_price or o.limit_price or 0)
            qty = float(o.filled_quantity or o.quantity or 0)
            trades.append(
                {
                    "date": o.created_at.date().isoformat() if o.created_at else None,
                    "symbol": o.symbol,
                    "side": o.side.value if o.side else "unknown",
                    "quantity": qty,
                    "price": price,
                    "total": round(qty * price, 2),
                    "status": o.status.value if o.status else "unknown",
                    "is_paper": o.is_paper,
                    "order_type": o.order_type.value if o.order_type else "unknown",
                }
            )

        return {
            "period": {
                "start": start_date.isoformat() if start_date else None,
                "end": end_date.isoformat() if end_date else None,
            },
            "summary": {
                "total_trades": len(orders),
                "buy_trades": buy_count,
                "sell_trades": sell_count,
                "total_volume": round(total_volume, 2),
            },
            "trades": trades,
        }


# =============================================================================
# REPORT FORMATTERS
# =============================================================================


class BaseReportFormatter:
    """Base class for report formatters."""

    def format(self, data: dict, config: ReportConfig) -> bytes:
        raise NotImplementedError


class HTMLReportFormatter(BaseReportFormatter):
    """Generate HTML reports."""

    def format(self, data: dict, config: ReportConfig) -> bytes:
        html = self._build_html(data, config)
        return html.encode("utf-8")

    def _build_html(self, data: dict, config: ReportConfig) -> str:
        """Build HTML report."""
        title = self._get_title(config.report_type)

        html = f"""
<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>{title}</title>
    <style>
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            max-width: 1200px;
            margin: 0 auto;
            padding: 20px;
            color: #333;
        }}
        h1 {{ color: #1a73e8; border-bottom: 2px solid #1a73e8; padding-bottom: 10px; }}
        h2 {{ color: #5f6368; margin-top: 30px; }}
        table {{
            width: 100%;
            border-collapse: collapse;
            margin: 20px 0;
        }}
        th, td {{
            padding: 12px;
            text-align: left;
            border-bottom: 1px solid #e0e0e0;
        }}
        th {{ background-color: #f8f9fa; font-weight: 600; }}
        tr:hover {{ background-color: #f5f5f5; }}
        .positive {{ color: #0d904f; }}
        .negative {{ color: #c5221f; }}
        .summary-box {{
            background: #f8f9fa;
            padding: 20px;
            border-radius: 8px;
            margin: 20px 0;
        }}
        .metric {{
            display: inline-block;
            margin-right: 30px;
        }}
        .metric-value {{ font-size: 24px; font-weight: bold; }}
        .metric-label {{ font-size: 12px; color: #5f6368; }}
        .footer {{
            margin-top: 40px;
            padding-top: 20px;
            border-top: 1px solid #e0e0e0;
            font-size: 12px;
            color: #5f6368;
        }}
    </style>
</head>
<body>
    <h1>{title}</h1>
    <p>Generated: {datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")}</p>

    {self._format_content(data, config)}

    <div class="footer">
        <p>Strategy Investor - AI-Powered Investment Advisory</p>
        <p>This report is for informational purposes only and does not constitute investment advice.</p>
    </div>
</body>
</html>
        """
        return html.strip()

    def _get_title(self, report_type: ReportType) -> str:
        """Get report title."""
        titles = {
            ReportType.PORTFOLIO_SUMMARY: "Portfolio Summary Report",
            ReportType.PERFORMANCE: "Performance Report",
            ReportType.TAX_REPORT: "Tax Report",
            ReportType.TRADING_ACTIVITY: "Trading Activity Report",
            ReportType.HOLDINGS: "Holdings Report",
            ReportType.ANALYSIS: "Analysis Report",
            ReportType.RISK: "Risk Report",
        }
        return titles.get(report_type, "Report")

    def _format_content(self, data: dict, config: ReportConfig) -> str:
        """Format report content based on type."""
        if config.report_type == ReportType.PORTFOLIO_SUMMARY:
            return self._format_portfolio_summary(data)
        elif config.report_type == ReportType.PERFORMANCE:
            return self._format_performance(data)
        elif config.report_type == ReportType.TAX_REPORT:
            return self._format_tax_report(data)
        elif config.report_type == ReportType.TRADING_ACTIVITY:
            return self._format_trading_activity(data)
        else:
            return f"<pre>{data}</pre>"

    def _format_portfolio_summary(self, data: dict) -> str:
        """Format portfolio summary."""
        html = ""

        for portfolio in data.get("portfolios", []):
            html += f"""
            <h2>{portfolio["name"]}</h2>

            <div class="summary-box">
                <div class="metric">
                    <div class="metric-value">${portfolio["total_value"]:,.2f}</div>
                    <div class="metric-label">Total Value</div>
                </div>
                <div class="metric">
                    <div class="metric-value {"positive" if portfolio["total_gain"] >= 0 else "negative"}">
                        ${portfolio["total_gain"]:+,.2f} ({portfolio["total_gain_pct"]:+.2f}%)
                    </div>
                    <div class="metric-label">Total Gain/Loss</div>
                </div>
            </div>

            <table>
                <thead>
                    <tr>
                        <th>Symbol</th>
                        <th>Shares</th>
                        <th>Price</th>
                        <th>Market Value</th>
                        <th>Cost Basis</th>
                        <th>Gain/Loss</th>
                        <th>Weight</th>
                    </tr>
                </thead>
                <tbody>
            """

            for pos in portfolio.get("positions", []):
                gain_class = "positive" if pos["gain"] >= 0 else "negative"
                html += f"""
                    <tr>
                        <td><strong>{pos["symbol"]}</strong></td>
                        <td>{pos["shares"]}</td>
                        <td>${pos["current_price"]:.2f}</td>
                        <td>${pos["market_value"]:,.2f}</td>
                        <td>${pos["cost_basis"]:,.2f}</td>
                        <td class="{gain_class}">${pos["gain"]:+,.2f} ({pos["gain_pct"]:+.2f}%)</td>
                        <td>{pos["weight"]:.2f}%</td>
                    </tr>
                """

            html += """
                </tbody>
            </table>
            """

        return html

    def _format_performance(self, data: dict) -> str:
        """Format performance report."""
        returns = data.get("returns", {})
        risk = data.get("risk_metrics", {})

        return f"""
        <div class="summary-box">
            <h3>Returns</h3>
            <div class="metric">
                <div class="metric-value">{returns.get("total_return", 0):.2f}%</div>
                <div class="metric-label">Total Return</div>
            </div>
            <div class="metric">
                <div class="metric-value">{returns.get("annualized_return", 0):.2f}%</div>
                <div class="metric-label">Annualized</div>
            </div>
            <div class="metric">
                <div class="metric-value">{returns.get("ytd_return", 0):.2f}%</div>
                <div class="metric-label">YTD</div>
            </div>
        </div>

        <div class="summary-box">
            <h3>Risk Metrics</h3>
            <div class="metric">
                <div class="metric-value">{risk.get("sharpe_ratio", 0):.2f}</div>
                <div class="metric-label">Sharpe Ratio</div>
            </div>
            <div class="metric">
                <div class="metric-value">{risk.get("volatility", 0):.2f}%</div>
                <div class="metric-label">Volatility</div>
            </div>
            <div class="metric">
                <div class="metric-value">{risk.get("max_drawdown", 0):.2f}%</div>
                <div class="metric-label">Max Drawdown</div>
            </div>
        </div>
        """

    def _format_tax_report(self, data: dict) -> str:
        """Format tax report."""
        gains = data.get("realized_gains", {})
        losses = data.get("realized_losses", {})
        dividends = data.get("dividends", {})

        return f"""
        <h2>Tax Year {data.get("tax_year", "")}</h2>

        <div class="summary-box">
            <h3>Realized Gains/Losses</h3>
            <table>
                <tr><th></th><th>Short-Term</th><th>Long-Term</th><th>Total</th></tr>
                <tr>
                    <td>Gains</td>
                    <td class="positive">${gains.get("short_term", 0):,.2f}</td>
                    <td class="positive">${gains.get("long_term", 0):,.2f}</td>
                    <td class="positive">${gains.get("total", 0):,.2f}</td>
                </tr>
                <tr>
                    <td>Losses</td>
                    <td class="negative">${losses.get("short_term", 0):,.2f}</td>
                    <td class="negative">${losses.get("long_term", 0):,.2f}</td>
                    <td class="negative">${losses.get("total", 0):,.2f}</td>
                </tr>
                <tr>
                    <td><strong>Net</strong></td>
                    <td></td>
                    <td></td>
                    <td><strong>${data.get("net_gain", 0):,.2f}</strong></td>
                </tr>
            </table>
        </div>

        <div class="summary-box">
            <h3>Dividends</h3>
            <table>
                <tr><td>Qualified Dividends</td><td>${dividends.get("qualified", 0):,.2f}</td></tr>
                <tr><td>Ordinary Dividends</td><td>${dividends.get("ordinary", 0):,.2f}</td></tr>
                <tr><td><strong>Total</strong></td><td><strong>${dividends.get("total", 0):,.2f}</strong></td></tr>
            </table>
        </div>
        """

    def _format_trading_activity(self, data: dict) -> str:
        """Format trading activity report."""
        summary = data.get("summary", {})
        trades = data.get("trades", [])

        html = f"""
        <div class="summary-box">
            <div class="metric">
                <div class="metric-value">{summary.get("total_trades", 0)}</div>
                <div class="metric-label">Total Trades</div>
            </div>
            <div class="metric">
                <div class="metric-value">${summary.get("total_volume", 0):,.2f}</div>
                <div class="metric-label">Total Volume</div>
            </div>
            <div class="metric">
                <div class="metric-value">${summary.get("total_fees", 0):,.2f}</div>
                <div class="metric-label">Total Fees</div>
            </div>
        </div>

        <table>
            <thead>
                <tr>
                    <th>Date</th>
                    <th>Symbol</th>
                    <th>Side</th>
                    <th>Quantity</th>
                    <th>Price</th>
                    <th>Total</th>
                    <th>Fees</th>
                </tr>
            </thead>
            <tbody>
        """

        for trade in trades[:50]:  # Limit to 50 trades
            html += f"""
                <tr>
                    <td>{trade.get("date", "")}</td>
                    <td><strong>{trade.get("symbol", "")}</strong></td>
                    <td>{trade.get("side", "").upper()}</td>
                    <td>{trade.get("quantity", 0)}</td>
                    <td>${trade.get("price", 0):.2f}</td>
                    <td>${trade.get("total", 0):,.2f}</td>
                    <td>${trade.get("fees", 0):.2f}</td>
                </tr>
            """

        html += """
            </tbody>
        </table>
        """

        return html


class JSONReportFormatter(BaseReportFormatter):
    """Generate JSON reports."""

    def format(self, data: dict, config: ReportConfig) -> bytes:
        import json

        report = {
            "report_type": config.report_type.value,
            "generated_at": datetime.now(UTC).isoformat(),
            "period": {
                "start": config.start_date.isoformat() if config.start_date else None,
                "end": config.end_date.isoformat() if config.end_date else None,
            },
            "data": data,
        }

        return json.dumps(report, indent=2, default=str).encode("utf-8")


class PDFReportFormatter(BaseReportFormatter):
    """Generate real PDF reports using reportlab.

    Produces a proper PDF binary (``%PDF-`` header) that can be opened in
    any PDF reader.  Uses the same data structures as the HTML formatter but
    renders them via reportlab's Platypus layout engine.
    """

    # ── colour palette (RGB tuples 0-1) ──────────────────────────────
    _BLUE = (0.102, 0.451, 0.910)  # #1a73e8
    _GREY = (0.373, 0.388, 0.404)  # #5f6368
    _GREEN = (0.051, 0.565, 0.310)  # #0d904f
    _RED = (0.773, 0.133, 0.122)  # #c5221f
    _LIGHT_BG = (0.973, 0.976, 0.980)  # #f8f9fa
    _WHITE = (1, 1, 1)

    def format(self, data: dict, config: ReportConfig) -> bytes:
        import io

        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import mm
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

        buf = io.BytesIO()
        doc = SimpleDocTemplate(
            buf,
            pagesize=A4,
            leftMargin=20 * mm,
            rightMargin=20 * mm,
            topMargin=20 * mm,
            bottomMargin=20 * mm,
        )

        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            "ReportTitle",
            parent=styles["Heading1"],
            fontSize=18,
            textColor=colors.Color(*self._BLUE),
            spaceAfter=4,
        )
        subtitle_style = ParagraphStyle(
            "ReportSubtitle",
            parent=styles["Normal"],
            fontSize=9,
            textColor=colors.Color(*self._GREY),
            spaceAfter=12,
        )
        h2_style = ParagraphStyle(
            "H2",
            parent=styles["Heading2"],
            fontSize=13,
            textColor=colors.Color(*self._GREY),
            spaceBefore=14,
            spaceAfter=6,
        )
        body_style = styles["Normal"]
        footer_style = ParagraphStyle(
            "Footer",
            parent=styles["Normal"],
            fontSize=7,
            textColor=colors.Color(*self._GREY),
        )

        elements: list = []

        # Title
        titles_map = {
            ReportType.PORTFOLIO_SUMMARY: "Portfolio Summary Report",
            ReportType.PERFORMANCE: "Performance Report",
            ReportType.TAX_REPORT: "Tax Report",
            ReportType.TRADING_ACTIVITY: "Trading Activity Report",
            ReportType.HOLDINGS: "Holdings Report",
            ReportType.ANALYSIS: "Analysis Report",
            ReportType.RISK: "Risk Report",
        }
        title_text = titles_map.get(config.report_type, "Report")
        elements.append(Paragraph(title_text, title_style))
        elements.append(
            Paragraph(
                f"Generated: {datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')}",
                subtitle_style,
            )
        )
        elements.append(Spacer(1, 6))

        # ── content by report type ───────────────────────────────────
        if config.report_type == ReportType.PORTFOLIO_SUMMARY:
            self._add_portfolio_summary(elements, data, h2_style, body_style)
        elif config.report_type == ReportType.PERFORMANCE:
            self._add_performance(elements, data, h2_style, body_style)
        elif config.report_type == ReportType.TAX_REPORT:
            self._add_tax_report(elements, data, h2_style, body_style)
        elif config.report_type == ReportType.TRADING_ACTIVITY:
            self._add_trading_activity(elements, data, h2_style, body_style)
        else:
            self._add_portfolio_summary(elements, data, h2_style, body_style)

        # Footer
        elements.append(Spacer(1, 24))
        elements.append(
            Paragraph(
                "Strategy Investor — AI-Powered Investment Advisory. "
                "This report is for informational purposes only and "
                "does not constitute investment advice.",
                footer_style,
            )
        )

        doc.build(elements)
        return buf.getvalue()

    # ── helper: build a styled table ─────────────────────────────────

    def _make_table(self, header: list[str], rows: list[list], col_widths=None):
        from reportlab.lib import colors
        from reportlab.platypus import Table, TableStyle

        table_data = [header, *rows]
        tbl = Table(table_data, colWidths=col_widths, repeatRows=1)
        tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.Color(*self._LIGHT_BG)),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("BOTTOMPADDING", (0, 0), (-1, 0), 6),
                    ("TOPPADDING", (0, 0), (-1, 0), 6),
                    ("BOTTOMPADDING", (0, 1), (-1, -1), 4),
                    ("TOPPADDING", (0, 1), (-1, -1), 4),
                    ("LINEBELOW", (0, 0), (-1, 0), 0.5, colors.Color(*self._GREY)),
                    ("LINEBELOW", (0, -1), (-1, -1), 0.5, colors.Color(*self._GREY)),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [self._WHITE, self._LIGHT_BG]),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ]
            )
        )
        return tbl

    # ── portfolio summary ────────────────────────────────────────────

    def _add_portfolio_summary(self, elements, data, h2_style, body_style):
        from reportlab.platypus import Paragraph, Spacer

        for portfolio in data.get("portfolios", []):
            elements.append(Spacer(1, 6))
            name = portfolio.get("name", "Portfolio")
            total_val = portfolio.get("total_value", 0)
            gain = portfolio.get("total_gain", 0)
            gain_pct = portfolio.get("total_gain_pct", 0)
            elements.append(
                Paragraph(
                    f"{name} &nbsp;&nbsp; "
                    f"<font size='10'>${total_val:,.2f}</font> &nbsp; "
                    f"<font size='9' color='{'green' if gain >= 0 else 'red'}'>"
                    f"${gain:+,.2f} ({gain_pct:+.2f}%)</font>",
                    h2_style,
                )
            )

            header = ["Symbol", "Shares", "Price", "Market Value", "Cost Basis", "Gain/Loss", "Wt%"]
            rows = []
            for pos in portfolio.get("positions", []):
                g = pos.get("gain", 0)
                rows.append(
                    [
                        pos.get("symbol", ""),
                        f"{pos.get('shares', 0):.0f}",
                        f"${pos.get('current_price', 0):.2f}",
                        f"${pos.get('market_value', 0):,.2f}",
                        f"${pos.get('cost_basis', 0):,.2f}",
                        f"${g:+,.2f} ({pos.get('gain_pct', 0):+.2f}%)",
                        f"{pos.get('weight', 0):.1f}%",
                    ]
                )
            if rows:
                elements.append(self._make_table(header, rows))
            elements.append(Spacer(1, 8))

    # ── performance ──────────────────────────────────────────────────

    def _add_performance(self, elements, data, h2_style, body_style):
        from reportlab.platypus import Paragraph, Spacer

        returns = data.get("returns", {})
        elements.append(Paragraph("Returns", h2_style))
        header = ["Metric", "Value"]
        rows = [
            ["Total Return", f"{returns.get('total_return', 0):.2f}%"],
            ["Annualized Return", f"{returns.get('annualized_return', 0):.2f}%"],
            ["YTD Return", f"{returns.get('ytd_return', 0):.2f}%"],
            ["Net Gain", f"${returns.get('net_gain', 0):,.2f}"],
            ["Total Cost", f"${returns.get('total_cost', 0):,.2f}"],
            ["Total Value", f"${returns.get('total_value', 0):,.2f}"],
        ]
        elements.append(self._make_table(header, rows))

        risk = data.get("risk_metrics", {})
        if risk:
            elements.append(Spacer(1, 10))
            elements.append(Paragraph("Risk Metrics", h2_style))
            rows = [
                ["Sharpe Ratio", f"{risk.get('sharpe_ratio', 0):.2f}"],
                ["Volatility", f"{risk.get('volatility', 0):.2f}%"],
                ["Max Drawdown", f"{risk.get('max_drawdown', 0):.2f}%"],
            ]
            elements.append(self._make_table(header, rows))

    # ── tax report ───────────────────────────────────────────────────

    def _add_tax_report(self, elements, data, h2_style, body_style):
        from reportlab.platypus import Paragraph, Spacer

        year = data.get("tax_year", "")
        proceeds = data.get("total_sell_proceeds", 0)
        elements.append(Paragraph(f"Tax Year {year}", h2_style))
        elements.append(
            Paragraph(
                f"Total Sell Proceeds: <b>${proceeds:,.2f}</b> "
                f"({data.get('transaction_count', 0)} transactions)",
                body_style,
            )
        )
        elements.append(Spacer(1, 6))

        txs = data.get("transactions", [])
        if txs:
            header = ["Date", "Symbol", "Shares", "Proceeds", "Paper"]
            rows = []
            for tx in txs:
                rows.append(
                    [
                        tx.get("date", ""),
                        tx.get("symbol", ""),
                        f"{tx.get('shares', 0):.0f}",
                        f"${tx.get('proceeds', 0):,.2f}",
                        "Yes" if tx.get("is_paper") else "No",
                    ]
                )
            elements.append(self._make_table(header, rows))

        note = data.get("note")
        if note:
            elements.append(Spacer(1, 8))
            elements.append(Paragraph(f"<i>{note}</i>", body_style))

    # ── trading activity ─────────────────────────────────────────────

    def _add_trading_activity(self, elements, data, h2_style, body_style):
        from reportlab.platypus import Paragraph, Spacer

        summary = data.get("summary", {})
        elements.append(
            Paragraph(
                f"Total Trades: <b>{summary.get('total_trades', 0)}</b> &nbsp; "
                f"Volume: <b>${summary.get('total_volume', 0):,.2f}</b>",
                body_style,
            )
        )
        elements.append(Spacer(1, 6))

        trades = data.get("trades", [])
        if trades:
            header = ["Date", "Symbol", "Side", "Qty", "Price", "Total", "Status"]
            rows = []
            for t in trades[:50]:
                rows.append(
                    [
                        t.get("date", ""),
                        t.get("symbol", ""),
                        t.get("side", "").upper(),
                        f"{t.get('quantity', 0)}",
                        f"${t.get('price', 0):.2f}",
                        f"${t.get('total', 0):,.2f}",
                        t.get("status", ""),
                    ]
                )
            elements.append(self._make_table(header, rows))


class ExcelReportFormatter(BaseReportFormatter):
    """Generate Excel (.xlsx) reports using openpyxl."""

    def format(self, data: dict, config: ReportConfig) -> bytes:
        import io

        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill

        wb = Workbook()
        ws = wb.active
        ws.title = config.report_type.value.replace("_", " ").title()

        header_font = Font(bold=True, size=12)
        header_fill = PatternFill(start_color="F8F9FA", end_color="F8F9FA", fill_type="solid")

        if config.report_type == ReportType.PORTFOLIO_SUMMARY:
            self._write_portfolio_summary(ws, data, header_font, header_fill)
        elif config.report_type == ReportType.PERFORMANCE:
            self._write_performance(ws, data, header_font, header_fill)
        elif config.report_type == ReportType.TAX_REPORT:
            self._write_tax_report(ws, data, header_font, header_fill)
        elif config.report_type == ReportType.TRADING_ACTIVITY:
            self._write_trading_activity(ws, data, header_font, header_fill)
        else:
            self._write_generic(ws, data, header_font, header_fill)

        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()

    def _write_header_row(self, ws, row: int, headers: list[str], font, fill):
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=row, column=col, value=header)
            cell.font = font
            cell.fill = fill

    def _write_portfolio_summary(self, ws, data: dict, font, fill):
        from openpyxl.styles import Font as XlFont

        row = 1
        ws.cell(row=row, column=1, value="Portfolio Summary Report").font = XlFont(
            bold=True, size=14
        )
        ws.cell(row=row + 1, column=1, value=f"Generated: {data.get('generated_at', '')}")
        row = 3

        for portfolio in data.get("portfolios", []):
            ws.cell(row=row, column=1, value=portfolio["name"]).font = XlFont(bold=True, size=12)
            ws.cell(row=row, column=2, value=f"Total: ${portfolio['total_value']:,.2f}")
            gain = portfolio["total_gain"]
            ws.cell(
                row=row,
                column=3,
                value=f"Gain: ${gain:+,.2f} ({portfolio['total_gain_pct']:+.2f}%)",
            )
            row += 1

            headers = [
                "Symbol",
                "Shares",
                "Price",
                "Market Value",
                "Cost Basis",
                "Gain/Loss",
                "Weight",
            ]
            self._write_header_row(ws, row, headers, font, fill)
            row += 1

            for pos in portfolio.get("positions", []):
                ws.cell(row=row, column=1, value=pos["symbol"])
                ws.cell(row=row, column=2, value=pos["shares"])
                ws.cell(row=row, column=3, value=pos["current_price"])
                ws.cell(row=row, column=4, value=pos["market_value"])
                ws.cell(row=row, column=5, value=pos["cost_basis"])
                ws.cell(row=row, column=6, value=pos["gain"])
                ws.cell(row=row, column=7, value=f"{pos['weight']}%")
                row += 1

            row += 1  # blank row between portfolios

    def _write_performance(self, ws, data: dict, font, fill):
        from openpyxl.styles import Font as XlFont

        ws.cell(row=1, column=1, value="Performance Report").font = XlFont(bold=True, size=14)
        returns = data.get("returns", {})
        row = 3
        for label, key in [
            ("Total Return", "total_return"),
            ("Net Gain", "net_gain"),
            ("Total Cost", "total_cost"),
            ("Total Value", "total_value"),
        ]:
            ws.cell(row=row, column=1, value=label).font = font
            ws.cell(row=row, column=2, value=returns.get(key, 0))
            row += 1

    def _write_tax_report(self, ws, data: dict, font, fill):
        from openpyxl.styles import Font as XlFont

        ws.cell(row=1, column=1, value=f"Tax Report — {data.get('tax_year', '')}").font = XlFont(
            bold=True, size=14
        )
        ws.cell(
            row=2,
            column=1,
            value=f"Total Sell Proceeds: ${data.get('total_sell_proceeds', 0):,.2f}",
        )
        row = 4

        headers = ["Date", "Symbol", "Shares", "Proceeds", "Paper?"]
        self._write_header_row(ws, row, headers, font, fill)
        row += 1

        for tx in data.get("transactions", []):
            ws.cell(row=row, column=1, value=tx.get("date", ""))
            ws.cell(row=row, column=2, value=tx.get("symbol", ""))
            ws.cell(row=row, column=3, value=tx.get("shares", 0))
            ws.cell(row=row, column=4, value=tx.get("proceeds", 0))
            ws.cell(row=row, column=5, value="Yes" if tx.get("is_paper") else "No")
            row += 1

    def _write_trading_activity(self, ws, data: dict, font, fill):
        from openpyxl.styles import Font as XlFont

        ws.cell(row=1, column=1, value="Trading Activity Report").font = XlFont(bold=True, size=14)
        summary = data.get("summary", {})
        ws.cell(row=2, column=1, value=f"Total Trades: {summary.get('total_trades', 0)}")
        ws.cell(row=2, column=2, value=f"Volume: ${summary.get('total_volume', 0):,.2f}")
        row = 4

        headers = ["Date", "Symbol", "Side", "Quantity", "Price", "Total", "Status"]
        self._write_header_row(ws, row, headers, font, fill)
        row += 1

        for trade in data.get("trades", []):
            ws.cell(row=row, column=1, value=trade.get("date", ""))
            ws.cell(row=row, column=2, value=trade.get("symbol", ""))
            ws.cell(row=row, column=3, value=trade.get("side", "").upper())
            ws.cell(row=row, column=4, value=trade.get("quantity", 0))
            ws.cell(row=row, column=5, value=trade.get("price", 0))
            ws.cell(row=row, column=6, value=trade.get("total", 0))
            ws.cell(row=row, column=7, value=trade.get("status", ""))
            row += 1

    def _write_generic(self, ws, data: dict, font, fill):
        """Fallback: dump top-level keys/values."""
        import json

        from openpyxl.styles import Font as XlFont

        ws.cell(row=1, column=1, value="Report").font = XlFont(bold=True, size=14)
        row = 3
        for key, val in data.items():
            ws.cell(row=row, column=1, value=key).font = font
            ws.cell(
                row=row,
                column=2,
                value=json.dumps(val, default=str) if isinstance(val, dict | list) else str(val),
            )
            row += 1


# =============================================================================
# REPORT SERVICE
# =============================================================================


class ReportService:
    """
    Service for generating reports.

    Usage:
        service = ReportService()

        config = ReportConfig(
            report_type=ReportType.PORTFOLIO_SUMMARY,
            format=ReportFormat.HTML,
        )

        content = service.generate_report(user_id, config)
    """

    def __init__(self):
        self._jobs: dict[str, ReportJob] = {}
        self._data_gatherer = ReportDataGatherer()
        self._formatters: dict[ReportFormat, BaseReportFormatter] = {
            ReportFormat.HTML: HTMLReportFormatter(),
            ReportFormat.JSON: JSONReportFormatter(),
            ReportFormat.PDF: PDFReportFormatter(),
            ReportFormat.EXCEL: ExcelReportFormatter(),
        }

    def create_report_job(
        self,
        user_id: str,
        config: ReportConfig,
    ) -> ReportJob:
        """Create a new report generation job."""
        import uuid

        job = ReportJob(
            job_id=str(uuid.uuid4()),
            user_id=user_id,
            config=config,
        )

        self._jobs[job.job_id] = job
        return job

    def generate_report(
        self,
        user_id: str,
        config: ReportConfig,
        db: Session | None = None,
    ) -> bytes:
        """Generate a report synchronously."""
        data = self._gather_data(user_id, config, db=db)

        formatter = self._formatters.get(config.format)
        if not formatter:
            formatter = self._formatters[ReportFormat.JSON]

        return formatter.format(data, config)

    def process_job(self, job_id: str, db: Session | None = None) -> bytes | None:
        """Process a report job and return its bytes content."""
        job = self._jobs.get(job_id)
        if not job:
            return None

        job.status = "processing"

        try:
            content = self.generate_report(job.user_id, job.config, db=db)
            job.status = "completed"
            job.completed_at = datetime.now(UTC)
            job.file_size = len(content)
            return content

        except Exception as exc:
            logger.error("Report generation failed for job %s: %s", job_id, exc)
            job.status = "failed"
            job.error = str(exc)
            return None

    def get_job(self, job_id: str) -> ReportJob | None:
        """Get a report job."""
        return self._jobs.get(job_id)

    def _gather_data(
        self,
        user_id: str,
        config: ReportConfig,
        db: Session | None = None,
    ) -> dict[str, Any]:
        """Gather data for report, passing db session to data gatherer."""
        if db is None:
            raise ValueError("Database session is required for report generation")

        if config.report_type == ReportType.PORTFOLIO_SUMMARY:
            return self._data_gatherer.get_portfolio_summary(
                user_id,
                db,
                config.portfolio_id,
            )
        elif config.report_type == ReportType.PERFORMANCE:
            return self._data_gatherer.get_performance_data(
                user_id,
                db,
                config.portfolio_id,
                config.start_date,
                config.end_date,
            )
        elif config.report_type == ReportType.TAX_REPORT:
            year = config.end_date.year if config.end_date else datetime.now(UTC).year
            return self._data_gatherer.get_tax_data(
                user_id,
                db,
                year,
            )
        elif config.report_type == ReportType.TRADING_ACTIVITY:
            return self._data_gatherer.get_trading_activity(
                user_id,
                db,
                config.start_date,
                config.end_date,
            )
        elif config.report_type in (ReportType.HOLDINGS, ReportType.ANALYSIS, ReportType.RISK):
            # Holdings and Risk reuse portfolio summary data (same positions view)
            return self._data_gatherer.get_portfolio_summary(
                user_id,
                db,
                config.portfolio_id,
            )
        else:
            return {}


# =============================================================================
# SINGLETON
# =============================================================================

_report_service: ReportService | None = None


def get_report_service() -> ReportService:
    """Get singleton report service."""
    global _report_service
    if _report_service is None:
        _report_service = ReportService()
    return _report_service
