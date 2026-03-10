# ADR-002: Remove Alpaca Broker Integration

**Date:** November 2025
**Status:** Accepted

## Context

The platform originally integrated with Alpaca as the primary broker for live and paper trading. Over time, several issues emerged:

1. Alpaca's API had rate-limiting changes that broke our real-time position tracking
2. The Alpaca SDK introduced breaking changes across minor versions
3. We needed a more flexible broker abstraction to support future broker options
4. Paper trading needed to work independently of any broker for development/testing

## Decision

Remove the direct Alpaca dependency and build a **broker-agnostic abstraction layer** (`BrokerService`) that:
- Provides a unified interface for order placement, position tracking, and account info
- Includes a fully self-contained paper trading engine (JSON-based, no external API needed)
- Can be re-connected to Alpaca or any other broker by implementing the interface

## Consequences

### Positive
- Paper trading works offline with zero external dependencies
- Broker-agnostic interface makes adding new brokers straightforward
- Eliminated Alpaca SDK version-pinning issues
- Simpler CI — no need to mock Alpaca API responses in every test

### Negative
- Lost real-time market data streaming from Alpaca (replaced by FMP polling)
- Paper trading uses simulated fills without real order book depth
- Need to re-integrate when ready for live trading (interface exists, just needs wiring)

### Files Affected
- `src/services/broker_service.py` — new unified broker interface
- `archive/settings.py.pre-alpaca-removal.bak` — preserved for reference
- Removed: `alpaca-trade-api` from `requirements.txt`
