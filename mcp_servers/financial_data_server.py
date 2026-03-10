#!/usr/bin/env python3
"""
Strategy Investor — Financial Data MCP Server

Custom Model Context Protocol server that wraps the project's
DataProviderRouter (FMP → Polygon → Tiingo → yfinance) so that
any MCP-compatible AI assistant can fetch live market data,
fundamentals, valuations, and provider health status directly.

Run standalone:
    python mcp_servers/financial_data_server.py

Or via VS Code MCP config (.vscode/mcp.json) — already wired.
"""

import json
import logging
import os
import sys
from typing import Any

# ---------------------------------------------------------------------------
# Ensure the project root is on sys.path so we can import src.*
# ---------------------------------------------------------------------------
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

# ---------------------------------------------------------------------------
# Logging (stderr only — stdout is reserved for MCP JSON-RPC)
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    stream=sys.stderr,
)
logger = logging.getLogger("financial-data-mcp")

# ---------------------------------------------------------------------------
# MCP SDK
# ---------------------------------------------------------------------------
try:
    from mcp.server import Server
    from mcp.server.stdio import stdio_server
    from mcp.types import TextContent, Tool
except ImportError:
    logger.error(
        "mcp package not installed. Install with:  pip install mcp\n"
        "Or:  pip install 'mcp[cli]'"
    )
    sys.exit(1)

# ---------------------------------------------------------------------------
# Project imports (lazy — loaded per-request to keep startup fast)
# ---------------------------------------------------------------------------

def _get_router():
    """Lazy import of DataProviderRouter singleton."""
    from src.services.data_provider_router import get_data_router
    return get_data_router()


def _get_fmp_client():
    """Lazy import of FMPClient."""
    from src.services.fmp_client import FMPClient
    return FMPClient()


# ---------------------------------------------------------------------------
# Server definition
# ---------------------------------------------------------------------------
server = Server("financial-data")


@server.list_tools()
async def list_tools() -> list[Tool]:
    """Advertise available tools to the MCP host."""
    return [
        Tool(
            name="get_stock_fundamentals",
            description=(
                "Fetch fundamental data for a stock ticker (price, P/E, market cap, "
                "revenue, EPS, etc.) using the 4-level failover chain: "
                "FMP → Polygon → Tiingo → yfinance."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "ticker": {
                        "type": "string",
                        "description": "Stock ticker symbol, e.g. AAPL, MSFT, GOOGL",
                    }
                },
                "required": ["ticker"],
            },
        ),
        Tool(
            name="get_bulk_fundamentals",
            description=(
                "Fetch fundamentals for multiple tickers in parallel (up to 8 concurrent). "
                "Returns a dict keyed by ticker."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "tickers": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "List of ticker symbols, e.g. ['AAPL', 'MSFT']",
                    }
                },
                "required": ["tickers"],
            },
        ),
        Tool(
            name="get_valuation_data",
            description=(
                "Fetch valuation data (DCF intrinsic value, analyst ratings, etc.) "
                "for a stock ticker."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "ticker": {
                        "type": "string",
                        "description": "Stock ticker symbol",
                    }
                },
                "required": ["ticker"],
            },
        ),
        Tool(
            name="get_dcf_value",
            description=(
                "Get the DCF (Discounted Cash Flow) intrinsic value for a stock "
                "from Financial Modeling Prep."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "ticker": {
                        "type": "string",
                        "description": "Stock ticker symbol",
                    }
                },
                "required": ["ticker"],
            },
        ),
        Tool(
            name="get_analyst_ratings",
            description="Get analyst consensus ratings and price targets for a stock.",
            inputSchema={
                "type": "object",
                "properties": {
                    "ticker": {
                        "type": "string",
                        "description": "Stock ticker symbol",
                    }
                },
                "required": ["ticker"],
            },
        ),
        Tool(
            name="get_financial_ratios",
            description=(
                "Get key financial ratios (P/E, P/B, ROE, debt ratios, etc.) "
                "for a stock from FMP."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "ticker": {
                        "type": "string",
                        "description": "Stock ticker symbol",
                    }
                },
                "required": ["ticker"],
            },
        ),
        Tool(
            name="screen_stocks",
            description=(
                "Screen stocks by market cap, sector, P/E ratio, volume, and other "
                "criteria using FMP stock screener."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "market_cap_min": {
                        "type": "number",
                        "description": "Minimum market cap in USD (e.g. 1000000000 for $1B)",
                    },
                    "market_cap_max": {
                        "type": "number",
                        "description": "Maximum market cap in USD",
                    },
                    "sector": {
                        "type": "string",
                        "description": "Sector filter (e.g. Technology, Healthcare)",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Max results (default 20)",
                        "default": 20,
                    },
                },
                "required": [],
            },
        ),
        Tool(
            name="get_provider_status",
            description=(
                "Get the health status of all data providers (FMP, Polygon, Tiingo, "
                "yfinance) including circuit breaker states, failure counts, and latency."
            ),
            inputSchema={
                "type": "object",
                "properties": {},
                "required": [],
            },
        ),
        Tool(
            name="reset_provider_circuit",
            description=(
                "Reset a data provider's circuit breaker back to CLOSED state. "
                "Useful when a provider was temporarily down and has recovered."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "provider": {
                        "type": "string",
                        "enum": ["fmp", "polygon", "tiingo", "yfinance"],
                        "description": "Provider name to reset",
                    }
                },
                "required": ["provider"],
            },
        ),
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict[str, Any]) -> list[TextContent]:
    """Dispatch tool calls to the appropriate handler."""
    try:
        result = _dispatch(name, arguments)
        return [TextContent(type="text", text=json.dumps(result, indent=2, default=str))]
    except Exception as e:
        logger.exception(f"Tool {name} failed")
        return [
            TextContent(
                type="text",
                text=json.dumps({"error": str(e), "tool": name}, indent=2),
            )
        ]


def _dispatch(name: str, args: dict[str, Any]) -> Any:
    """Route a tool call to the correct project function."""

    if name == "get_stock_fundamentals":
        router = _get_router()
        return router.get_fundamentals(args["ticker"].upper())

    elif name == "get_bulk_fundamentals":
        router = _get_router()
        tickers = [t.upper() for t in args["tickers"]]
        return router.get_bulk_fundamentals(tickers)

    elif name == "get_valuation_data":
        router = _get_router()
        return router.get_valuation_data(args["ticker"].upper())

    elif name == "get_dcf_value":
        client = _get_fmp_client()
        return client.get_dcf(args["ticker"].upper())

    elif name == "get_analyst_ratings":
        client = _get_fmp_client()
        return client.get_rating(args["ticker"].upper())

    elif name == "get_financial_ratios":
        client = _get_fmp_client()
        return client.get_financial_ratios(args["ticker"].upper())

    elif name == "screen_stocks":
        client = _get_fmp_client()
        return client.screen_stocks(**args)

    elif name == "get_provider_status":
        router = _get_router()
        return router.get_status()

    elif name == "reset_provider_circuit":
        router = _get_router()
        router.reset_circuit(args["provider"])
        return {"status": "ok", "provider": args["provider"], "message": "Circuit reset to CLOSED"}

    else:
        raise ValueError(f"Unknown tool: {name}")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
async def main():
    logger.info("Starting Financial Data MCP server...")
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
