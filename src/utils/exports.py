"""
Report Export Module

Generate PDF and Excel reports from portfolio analysis results.
"""

import io
import logging
from datetime import UTC, datetime
from typing import Any

import pandas as pd

logger = logging.getLogger(__name__)


class ReportExporter:
    """
    Export analysis results to various formats.

    Supports:
    - PDF reports with charts
    - Excel workbooks with multiple sheets
    - CSV data exports
    - JSON structured exports
    """

    def __init__(self, analysis_results: dict[str, Any]):
        """
        Initialize exporter with analysis results.

        Args:
            analysis_results: Output from Director.run_analysis()
        """
        self.results = analysis_results
        self.generated_at = datetime.now(UTC)

    def to_excel(self) -> bytes:
        """
        Generate Excel workbook with analysis data.

        Returns:
            Excel file as bytes
        """
        output = io.BytesIO()

        with pd.ExcelWriter(output, engine="openpyxl") as writer:
            # Summary sheet
            self._write_summary_sheet(writer)

            # Holdings sheet
            self._write_holdings_sheet(writer)

            # Allocations sheet
            self._write_allocations_sheet(writer)

            # Risk metrics sheet
            self._write_risk_sheet(writer)

            # Recommendations sheet
            self._write_recommendations_sheet(writer)

        output.seek(0)
        return output.getvalue()

    def _write_summary_sheet(self, writer: pd.ExcelWriter):
        """Write portfolio summary."""
        summary_data = {
            "Metric": [
                "Report Generated",
                "Total Portfolio Value",
                "Number of Holdings",
                "Analysis Status",
                "Risk Profile",
            ],
            "Value": [
                self.generated_at.strftime("%Y-%m-%d %H:%M:%S"),
                f"${self.results.get('portfolio_value', 0):,.2f}",
                len(self.results.get("holdings", [])),
                self.results.get("status", "completed"),
                self.results.get("risk_profile", "moderate"),
            ],
        }

        df = pd.DataFrame(summary_data)
        df.to_excel(writer, sheet_name="Summary", index=False)

    def _write_holdings_sheet(self, writer: pd.ExcelWriter):
        """Write detailed holdings."""
        holdings = self.results.get("holdings", [])

        if not holdings:
            df = pd.DataFrame({"Message": ["No holdings data available"]})
        else:
            holdings_data = []
            for h in holdings:
                holdings_data.append(
                    {
                        "Ticker": h.get("ticker", "N/A"),
                        "Company": h.get("name", h.get("ticker", "N/A")),
                        "Shares": h.get("shares", 0),
                        "Current Price": h.get("current_price", 0),
                        "Market Value": h.get("market_value", 0),
                        "Weight (%)": h.get("weight", 0) * 100,
                        "Sector": h.get("sector", "N/A"),
                        "Verdict": h.get("verdict", "N/A"),
                        "Confidence": h.get("confidence", 0),
                    }
                )
            df = pd.DataFrame(holdings_data)

        df.to_excel(writer, sheet_name="Holdings", index=False)

    def _write_allocations_sheet(self, writer: pd.ExcelWriter):
        """Write allocation breakdowns."""
        allocations = self.results.get("allocation", {})

        # Sector allocation
        sectors = allocations.get("by_sector", {})
        if sectors:
            sector_df = pd.DataFrame(
                [{"Sector": k, "Weight (%)": v * 100} for k, v in sectors.items()]
            )
            sector_df.to_excel(writer, sheet_name="Sector Allocation", index=False)

        # Asset type allocation
        asset_types = allocations.get("by_type", {})
        if asset_types:
            type_df = pd.DataFrame(
                [{"Asset Type": k, "Weight (%)": v * 100} for k, v in asset_types.items()]
            )
            type_df.to_excel(writer, sheet_name="Asset Allocation", index=False)

    def _write_risk_sheet(self, writer: pd.ExcelWriter):
        """Write risk metrics."""
        risk = self.results.get("risk_metrics", {})

        risk_data = {"Metric": [], "Value": [], "Description": []}

        metric_descriptions = {
            "volatility": ("Annualized Volatility", "Standard deviation of returns"),
            "sharpe_ratio": ("Sharpe Ratio", "Risk-adjusted return measure"),
            "sortino_ratio": ("Sortino Ratio", "Downside risk-adjusted return"),
            "max_drawdown": ("Maximum Drawdown", "Largest peak-to-trough decline"),
            "var_95": ("VaR (95%)", "Value at Risk at 95% confidence"),
            "cvar_95": ("CVaR (95%)", "Expected shortfall beyond VaR"),
            "beta": ("Beta", "Market sensitivity"),
            "alpha": ("Alpha", "Excess return over benchmark"),
            "treynor_ratio": ("Treynor Ratio", "Return per unit of systematic risk"),
            "information_ratio": ("Information Ratio", "Active return per tracking error"),
        }

        for key, value in risk.items():
            if key in metric_descriptions:
                name, desc = metric_descriptions[key]
                risk_data["Metric"].append(name)
                risk_data["Value"].append(
                    f"{value:.4f}" if isinstance(value, float) else str(value)
                )
                risk_data["Description"].append(desc)

        if risk_data["Metric"]:
            df = pd.DataFrame(risk_data)
            df.to_excel(writer, sheet_name="Risk Metrics", index=False)

    def _write_recommendations_sheet(self, writer: pd.ExcelWriter):
        """Write analysis recommendations."""
        recommendations = self.results.get("recommendations", [])

        if not recommendations:
            df = pd.DataFrame({"Message": ["No recommendations available"]})
        else:
            rec_data = []
            for i, rec in enumerate(recommendations, 1):
                if isinstance(rec, dict):
                    rec_data.append(
                        {
                            "#": i,
                            "Ticker": rec.get("ticker", "N/A"),
                            "Action": rec.get("action", "N/A"),
                            "Rationale": rec.get("rationale", "N/A"),
                            "Priority": rec.get("priority", "medium"),
                        }
                    )
                else:
                    rec_data.append({"#": i, "Recommendation": str(rec)})
            df = pd.DataFrame(rec_data)

        df.to_excel(writer, sheet_name="Recommendations", index=False)

    def to_csv(self, include_all: bool = False) -> dict[str, bytes]:
        """
        Generate CSV files for each data section.

        Args:
            include_all: Include all available data sections

        Returns:
            Dict mapping section name to CSV bytes
        """
        csv_files = {}

        # Holdings CSV
        holdings = self.results.get("holdings", [])
        if holdings:
            df = pd.DataFrame(holdings)
            csv_files["holdings.csv"] = df.to_csv(index=False).encode("utf-8")

        # Risk metrics CSV
        risk = self.results.get("risk_metrics", {})
        if risk:
            df = pd.DataFrame([risk])
            csv_files["risk_metrics.csv"] = df.to_csv(index=False).encode("utf-8")

        # Allocation CSV
        allocation = self.results.get("allocation", {})
        if allocation:
            flat_allocation = {}
            for category, values in allocation.items():
                if isinstance(values, dict):
                    for k, v in values.items():
                        flat_allocation[f"{category}_{k}"] = v
                else:
                    flat_allocation[category] = values
            df = pd.DataFrame([flat_allocation])
            csv_files["allocation.csv"] = df.to_csv(index=False).encode("utf-8")

        return csv_files

    def to_json(self) -> str:
        """
        Export analysis as JSON.

        Returns:
            JSON string
        """
        import json

        export_data = {"generated_at": self.generated_at.isoformat(), "analysis": self.results}

        return json.dumps(export_data, indent=2, default=str)

    def to_pdf(self) -> bytes:
        """
        Generate PDF report.

        Returns:
            PDF file as bytes
        """
        try:
            from reportlab.lib import colors  # noqa: F401
            from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT  # noqa: F401
            from reportlab.lib.pagesizes import A4, letter  # noqa: F401
            from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet  # noqa: F401
            from reportlab.lib.units import inch  # noqa: F401
            from reportlab.platypus import (  # noqa: F401
                Image,
                PageBreak,
                Paragraph,
                SimpleDocTemplate,
                Spacer,
                Table,
                TableStyle,
            )

            return self._generate_pdf_reportlab()
        except ImportError:
            logger.warning("reportlab not installed, generating simple PDF")
            return self._generate_simple_pdf()

    def _generate_pdf_reportlab(self) -> bytes:
        """Generate PDF using ReportLab."""
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_CENTER
        from reportlab.lib.pagesizes import letter
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import inch
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=letter)
        styles = getSampleStyleSheet()
        story = []

        # Title
        title_style = ParagraphStyle(
            "CustomTitle",
            parent=styles["Heading1"],
            fontSize=24,
            spaceAfter=30,
            alignment=TA_CENTER,
        )
        story.append(Paragraph("Portfolio Analysis Report", title_style))
        story.append(Spacer(1, 12))

        # Generated timestamp
        story.append(
            Paragraph(
                f"Generated: {self.generated_at.strftime('%Y-%m-%d %H:%M:%S')}", styles["Normal"]
            )
        )
        story.append(Spacer(1, 24))

        # Summary section
        story.append(Paragraph("Executive Summary", styles["Heading2"]))
        story.append(Spacer(1, 12))

        summary_data = [
            ["Metric", "Value"],
            ["Portfolio Value", f"${self.results.get('portfolio_value', 0):,.2f}"],
            ["Number of Holdings", str(len(self.results.get("holdings", [])))],
            ["Risk Profile", self.results.get("risk_profile", "N/A")],
            ["Status", self.results.get("status", "completed")],
        ]

        summary_table = Table(summary_data, colWidths=[3 * inch, 3 * inch])
        summary_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.darkblue),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
                    ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, 0), 12),
                    ("BOTTOMPADDING", (0, 0), (-1, 0), 12),
                    ("BACKGROUND", (0, 1), (-1, -1), colors.beige),
                    ("GRID", (0, 0), (-1, -1), 1, colors.black),
                ]
            )
        )
        story.append(summary_table)
        story.append(Spacer(1, 24))

        # Holdings section
        holdings = self.results.get("holdings", [])
        if holdings:
            story.append(Paragraph("Holdings", styles["Heading2"]))
            story.append(Spacer(1, 12))

            holdings_data = [["Ticker", "Weight", "Verdict", "Confidence"]]
            for h in holdings[:10]:  # Limit to top 10
                holdings_data.append(
                    [
                        h.get("ticker", "N/A"),
                        f"{h.get('weight', 0) * 100:.1f}%",
                        h.get("verdict", "N/A"),
                        f"{h.get('confidence', 0):.0%}",
                    ]
                )

            holdings_table = Table(
                holdings_data, colWidths=[1.5 * inch, 1.5 * inch, 1.5 * inch, 1.5 * inch]
            )
            holdings_table.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.darkblue),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
                        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                    ]
                )
            )
            story.append(holdings_table)
            story.append(Spacer(1, 24))

        # Risk Metrics section
        risk = self.results.get("risk_metrics", {})
        if risk:
            story.append(Paragraph("Risk Metrics", styles["Heading2"]))
            story.append(Spacer(1, 12))

            risk_data = [["Metric", "Value"]]
            risk_labels = {
                "volatility": "Volatility",
                "sharpe_ratio": "Sharpe Ratio",
                "max_drawdown": "Max Drawdown",
                "var_95": "VaR (95%)",
                "beta": "Beta",
            }
            for key, label in risk_labels.items():
                if key in risk:
                    value = risk[key]
                    formatted = f"{value:.4f}" if isinstance(value, float) else str(value)
                    risk_data.append([label, formatted])

            if len(risk_data) > 1:
                risk_table = Table(risk_data, colWidths=[3 * inch, 3 * inch])
                risk_table.setStyle(
                    TableStyle(
                        [
                            ("BACKGROUND", (0, 0), (-1, 0), colors.darkgreen),
                            ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
                            ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                        ]
                    )
                )
                story.append(risk_table)

        # Build PDF
        doc.build(story)
        buffer.seek(0)
        return buffer.getvalue()

    def _generate_simple_pdf(self) -> bytes:
        """
        Generate a simple text-based PDF as fallback.
        Uses basic text formatting without reportlab.
        """
        # Return a basic text representation as bytes
        # (In production, you'd want to ensure reportlab is installed)
        content = f"""
PORTFOLIO ANALYSIS REPORT
========================
Generated: {self.generated_at.strftime("%Y-%m-%d %H:%M:%S")}

SUMMARY
-------
Portfolio Value: ${self.results.get("portfolio_value", 0):,.2f}
Holdings: {len(self.results.get("holdings", []))}
Status: {self.results.get("status", "completed")}

HOLDINGS
--------
"""
        for h in self.results.get("holdings", []):
            content += f"- {h.get('ticker', 'N/A')}: {h.get('weight', 0) * 100:.1f}% ({h.get('verdict', 'N/A')})\n"

        return content.encode("utf-8")
