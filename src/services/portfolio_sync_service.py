"""
Portfolio Sync Service (v7.0 §4)

Pulls positions and balances from connected brokers (SnapTrade),
categorizes holdings, and upserts to synced_positions table.

Usage:
    svc = PortfolioSyncService(db)
    result = await svc.sync(user_id=1, connection_id=5)
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from src.config.settings import config
from src.database.broker_models import (
    BrokerConnection,
    BrokerProvider,
    ConnectionStatus,
    SyncedPosition,
)
from src.utils.crypto import decrypt_broker_secret

logger = logging.getLogger(__name__)


# ── Symbol type classification ───────────────────────────────────────────────

# Common crypto symbols (not exhaustive — SnapTrade includes a "type" field)
_CRYPTO_SYMBOLS = {
    "BTC",
    "ETH",
    "SOL",
    "ADA",
    "DOGE",
    "XRP",
    "DOT",
    "AVAX",
    "MATIC",
    "LINK",
    "UNI",
    "AAVE",
    "LTC",
    "BCH",
    "ATOM",
    "FIL",
    "NEAR",
    "APE",
}


def _classify_symbol(raw: dict[str, Any]) -> str:
    """
    Return one of: cs (common stock), et (ETF), crypto, option, bnd (bond), other.
    Uses SnapTrade's symbol.type when available, falls back to heuristics.
    """
    sym_info = raw.get("symbol", {})
    if isinstance(sym_info, dict):
        st = str(sym_info.get("type", "")).lower()
        if st in ("cs", "commonstock", "equity"):
            return "cs"
        if st in ("et", "etf"):
            return "et"
        if st in ("crypto", "cryptocurrency"):
            return "crypto"
        if st in ("option",):
            return "option"
        if st in ("bnd", "bond", "fi"):
            return "bnd"
        # Heuristic fallback
        ticker = str(sym_info.get("symbol", "")).upper()
    else:
        ticker = str(sym_info).upper()

    if ticker in _CRYPTO_SYMBOLS or ticker.endswith("USD") and len(ticker) <= 8:
        return "crypto"
    return "cs"  # default


def _extract_ticker(raw: dict[str, Any]) -> str:
    """Extract ticker string from SnapTrade holding object."""
    sym = raw.get("symbol", {})
    if isinstance(sym, dict):
        return str(sym.get("symbol", sym.get("id", ""))).upper()
    return str(sym).upper()


# ── Service ──────────────────────────────────────────────────────────────────


class PortfolioSyncService:
    """
    Syncs broker positions into the local synced_positions table.

    Workflow:
      1. Fetch all accounts for the SnapTrade user
      2. Fetch holdings for each account
      3. Upsert into synced_positions (INSERT … ON CONFLICT UPDATE)
      4. Remove stale positions that no longer exist at the broker
    """

    def __init__(self, db: Session):
        self.db = db

    async def sync(self, user_id: int, connection_id: int) -> dict[str, Any]:
        """
        Full sync for a single broker connection.

        Returns summary dict with counts.
        """
        conn = (
            self.db.query(BrokerConnection)
            .filter(
                BrokerConnection.id == connection_id,
                BrokerConnection.user_id == user_id,
                BrokerConnection.is_active.is_(True),
            )
            .first()
        )
        if not conn:
            logger.warning(f"No active connection {connection_id} for user {user_id}")
            return {"error": "Connection not found", "positions_synced": 0}

        if conn.provider == BrokerProvider.PAPER:
            return await self._sync_paper(conn)

        if conn.provider == BrokerProvider.SNAPTRADE:
            return await self._sync_snaptrade(conn)

        logger.warning(f"Unsupported provider: {conn.provider}")
        return {"error": f"Unsupported provider: {conn.provider}", "positions_synced": 0}

    # ── SnapTrade sync ───────────────────────────────────────────────────

    async def _sync_snaptrade(self, conn: BrokerConnection) -> dict[str, Any]:
        """Pull positions from SnapTrade and upsert into synced_positions."""
        user_secret = decrypt_broker_secret(conn.provider_user_secret or "")
        if not user_secret:
            return {"error": "Missing user secret", "positions_synced": 0}

        snap_user_id = conn.provider_user_id
        user_extra = {"userId": snap_user_id, "userSecret": user_secret}

        added = 0
        updated = 0
        removed = 0
        seen_keys: set[tuple[str, str]] = set()  # (account_id, symbol)

        try:
            from src.core.http_client import get_http_client

            client = get_http_client()
            # 1. List accounts (fresh signature per request)
            acct_headers, acct_params = self._snaptrade_auth(
                "/api/v1/accounts",
                extra_params=user_extra,
            )
            acct_resp = await client.get(
                "https://api.snaptrade.com/api/v1/accounts",
                headers=acct_headers,
                params=acct_params,
                timeout=20,
            )
            acct_resp.raise_for_status()
            accounts = acct_resp.json() if isinstance(acct_resp.json(), list) else []

            if not accounts:
                logger.info(f"No accounts found for SnapTrade user {snap_user_id}")

            # 2. Fetch holdings per account
            for acct in accounts:
                acct_id = str(acct.get("id", acct.get("brokerage_account_id", "")))

                hold_headers, hold_params = self._snaptrade_auth(
                    f"/api/v1/accounts/{acct_id}/holdings",
                    extra_params=user_extra,
                )
                holdings_resp = await client.get(
                    f"https://api.snaptrade.com/api/v1/accounts/{acct_id}/holdings",
                    headers=hold_headers,
                    params=hold_params,
                    timeout=20,
                )
                if holdings_resp.status_code != 200:
                    logger.warning(
                        f"Holdings fetch failed for account {acct_id}: {holdings_resp.status_code}"
                    )
                    continue

                data = holdings_resp.json()
                positions = data.get("positions", data) if isinstance(data, dict) else data
                if not isinstance(positions, list):
                    positions = []

                # 3. Upsert each position
                for pos in positions:
                    ticker = _extract_ticker(pos)
                    if not ticker:
                        continue

                    result = self._upsert_position(conn, acct_id, pos, ticker)
                    seen_keys.add((acct_id, ticker))
                    if result == "added":
                        added += 1
                    elif result == "updated":
                        updated += 1

            # 4. Remove stale positions (no longer at broker)
            all_synced = (
                self.db.query(SyncedPosition).filter(SyncedPosition.connection_id == conn.id).all()
            )
            for sp in all_synced:
                if (sp.account_id, sp.symbol) not in seen_keys:
                    self.db.delete(sp)
                    removed += 1

            # Update connection sync timestamp
            conn.last_sync_at = datetime.now(UTC)
            conn.connection_status = ConnectionStatus.CONNECTED
            conn.error_message = None
            self.db.commit()

            logger.info(
                f"SnapTrade sync complete for connection {conn.id}: +{added} ~{updated} -{removed}"
            )
            return {
                "positions_synced": added + updated,
                "positions_added": added,
                "positions_updated": updated,
                "positions_removed": removed,
                "synced_at": datetime.now(UTC).isoformat(),
            }

        except Exception as e:
            self.db.rollback()
            conn.error_message = str(e)[:500]
            self.db.commit()
            logger.error(f"SnapTrade sync failed for connection {conn.id}: {e}", exc_info=True)
            return {"error": str(e), "positions_synced": 0}

    # ── Position upsert helper ────────────────────────────────────────────

    def _extract_option_fields(self, pos: dict, sym_type: str) -> tuple:
        """Extract option-specific fields from a position dict.

        Returns (option_type, strike, expiry).
        """
        option_type = None
        strike = None
        expiry = None
        if sym_type != "option":
            return option_type, strike, expiry

        sym_info = pos.get("symbol", {})
        if not isinstance(sym_info, dict):
            return option_type, strike, expiry

        opt = sym_info.get("option_symbol", {})
        if not isinstance(opt, dict):
            return option_type, strike, expiry

        option_type = opt.get("option_type", "").lower() or None
        strike = Decimal(str(opt.get("strike_price", 0))) or None
        exp_str = opt.get("expiration_date")
        if exp_str:
            try:
                from datetime import date

                expiry = date.fromisoformat(exp_str[:10])
            except (ValueError, TypeError) as e:
                logger.debug("Failed to parse option expiry date '%s': %s", exp_str, e)

        return option_type, strike, expiry

    def _upsert_position(self, conn: BrokerConnection, acct_id: str, pos: dict, ticker: str) -> str:
        """Upsert a single position. Returns 'added' or 'updated'."""
        sym_type = _classify_symbol(pos)
        qty = Decimal(str(pos.get("units", pos.get("quantity", 0))))
        price = Decimal(str(pos.get("price", 0)))
        avg = Decimal(str(pos.get("average_purchase_price", price)))
        mv = qty * price
        currency = pos.get("currency", {})
        cur_code = currency.get("code", "USD") if isinstance(currency, dict) else "USD"

        option_type, strike, expiry = self._extract_option_fields(pos, sym_type)

        existing = (
            self.db.query(SyncedPosition)
            .filter(
                SyncedPosition.connection_id == conn.id,
                SyncedPosition.account_id == acct_id,
                SyncedPosition.symbol == ticker,
            )
            .first()
        )

        now = datetime.now(UTC)
        if existing:
            existing.quantity = qty
            existing.avg_cost = avg
            existing.current_price = price
            existing.market_value = mv
            existing.currency = cur_code
            existing.symbol_type = sym_type
            existing.option_type = option_type
            existing.strike_price = strike
            existing.expiry_date = expiry
            existing.last_synced_at = now
            existing.updated_at = now
            return "updated"
        else:
            new_pos = SyncedPosition(
                user_id=conn.user_id,
                connection_id=conn.id,
                account_id=acct_id,
                symbol=ticker,
                symbol_type=sym_type,
                quantity=qty,
                avg_cost=avg,
                current_price=price,
                market_value=mv,
                currency=cur_code,
                option_type=option_type,
                strike_price=strike,
                expiry_date=expiry,
                last_synced_at=now,
            )
            self.db.add(new_pos)
            return "added"

    # ── Paper trading sync ───────────────────────────────────────────────

    async def _sync_paper(self, conn: BrokerConnection) -> dict[str, Any]:
        """Sync paper trading positions to synced_positions for unified view."""
        from src.database.broker_models import PaperTradingAccount, PaperTradingPosition

        acct = (
            self.db.query(PaperTradingAccount)
            .filter(PaperTradingAccount.user_id == conn.user_id)
            .first()
        )
        if not acct:
            return {"positions_synced": 0}

        positions = (
            self.db.query(PaperTradingPosition)
            .filter(PaperTradingPosition.account_id == acct.id)
            .all()
        )

        added = 0
        updated = 0
        seen_symbols: set[str] = set()
        now = datetime.now(UTC)

        for p in positions:
            seen_symbols.add(p.ticker)
            existing = (
                self.db.query(SyncedPosition)
                .filter(
                    SyncedPosition.connection_id == conn.id,
                    SyncedPosition.symbol == p.ticker,
                )
                .first()
            )
            if existing:
                existing.quantity = p.shares
                existing.avg_cost = p.avg_cost
                existing.last_synced_at = now
                existing.updated_at = now
                updated += 1
            else:
                sp = SyncedPosition(
                    user_id=conn.user_id,
                    connection_id=conn.id,
                    symbol=p.ticker,
                    symbol_type="cs",
                    quantity=p.shares,
                    avg_cost=p.avg_cost,
                    last_synced_at=now,
                )
                self.db.add(sp)
                added += 1

        # Remove stale
        removed = 0
        stale = (
            self.db.query(SyncedPosition)
            .filter(
                SyncedPosition.connection_id == conn.id,
                SyncedPosition.symbol.notin_(seen_symbols) if seen_symbols else True,
            )
            .all()
        )
        for s in stale:
            if s.symbol not in seen_symbols:
                self.db.delete(s)
                removed += 1

        conn.last_sync_at = now
        self.db.commit()

        return {
            "positions_synced": added + updated,
            "positions_added": added,
            "positions_updated": updated,
            "positions_removed": removed,
            "synced_at": now.isoformat(),
        }

    # ── Helpers ──────────────────────────────────────────────────────────

    @staticmethod
    def _snaptrade_auth(
        api_path: str,
        extra_params: dict[str, str] | None = None,
        body: dict | None = None,
    ) -> tuple[dict[str, str], dict[str, str]]:
        """Build SnapTrade auth headers + query params for a single request."""
        from src.utils.snaptrade_auth import snaptrade_request_auth

        return snaptrade_request_auth(
            config.SNAPTRADE_CLIENT_ID or "",
            config.SNAPTRADE_CONSUMER_KEY or "",
            api_path,
            extra_params=extra_params,
            body=body,
        )
