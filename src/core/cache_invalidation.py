"""Cache invalidation utilities for structured cache key management.

Cache keys follow a namespace pattern for targeted invalidation::

    {namespace}:{identifier}:{suffix}

Examples::

    quote:AAPL:latest
    portfolio:42:positions
    analysis:MSFT:fundamental
    user:7:settings

Invalidation can target:

- Single key:  ``invalidate_key("quote:AAPL:latest")``
- By namespace + identifier:
  ``invalidate_for("quote", "AAPL")``  -- deletes all ``quote:AAPL:*`` keys
- By namespace:
  ``invalidate_namespace("quote")``  -- deletes ALL ``quote:*`` keys
"""

import logging

from src.core.redis_pool import get_redis

logger = logging.getLogger(__name__)

CACHE_KEY_SEPARATOR = ":"


def make_cache_key(namespace: str, identifier: str, suffix: str = "") -> str:
    """Build a structured cache key.

    Args:
        namespace: Category (e.g., ``'quote'``, ``'portfolio'``, ``'analysis'``).
        identifier: Entity ID (e.g., ticker symbol, user ID, portfolio ID).
        suffix: Optional sub-key (e.g., ``'latest'``, ``'positions'``).

    Returns:
        Colon-separated cache key string.
    """
    parts = [namespace, identifier]
    if suffix:
        parts.append(suffix)
    return CACHE_KEY_SEPARATOR.join(str(p) for p in parts)


def invalidate_key(key: str) -> int:
    """Delete a single cache key.

    Returns:
        1 if the key was deleted, 0 if it was not found or Redis is
        unavailable.
    """
    try:
        client = get_redis()
        if client is None:
            return 0
        result: int = client.delete(key)
        logger.debug("Cache invalidated: %s (deleted=%d)", key, result)
        return result
    except Exception as e:
        logger.warning("Cache invalidation failed for key %s: %s", key, e)
        return 0


def invalidate_for(namespace: str, identifier: str) -> int:
    """Delete all cache keys matching ``namespace:identifier:*``.

    Example::

        invalidate_for("quote", "AAPL")  # deletes quote:AAPL:*

    Returns:
        Number of keys deleted.
    """
    pattern = f"{namespace}{CACHE_KEY_SEPARATOR}{identifier}{CACHE_KEY_SEPARATOR}*"
    return _delete_by_pattern(pattern)


def invalidate_namespace(namespace: str) -> int:
    """Delete all cache keys in a namespace.

    Example::

        invalidate_namespace("quote")  # deletes ALL quote:* keys

    Use sparingly -- prefer :func:`invalidate_for` for targeted
    invalidation.

    Returns:
        Number of keys deleted.
    """
    pattern = f"{namespace}{CACHE_KEY_SEPARATOR}*"
    return _delete_by_pattern(pattern)


def invalidate_for_portfolio(portfolio_id: int) -> int:
    """Convenience: invalidate all caches related to a portfolio.

    Returns:
        Number of keys deleted.
    """
    count = invalidate_for("portfolio", str(portfolio_id))
    logger.info("Invalidated %d cache keys for portfolio %d", count, portfolio_id)
    return count


def invalidate_for_ticker(ticker: str) -> int:
    """Convenience: invalidate all caches related to a ticker symbol.

    Clears keys across the ``quote``, ``analysis``, ``fundamentals``,
    ``valuation``, and ``technical`` namespaces.

    Returns:
        Total number of keys deleted.
    """
    ticker = ticker.upper()
    total = 0
    for ns in (
        "quote",
        "analysis",
        "fundamentals",
        "valuation",
        "technical",
    ):
        total += invalidate_for(ns, ticker)
    logger.info("Invalidated %d cache keys for ticker %s", total, ticker)
    return total


def invalidate_for_user(user_id: int) -> int:
    """Convenience: invalidate all caches related to a user.

    Returns:
        Number of keys deleted.
    """
    count = invalidate_for("user", str(user_id))
    logger.info("Invalidated %d cache keys for user %d", count, user_id)
    return count


# ------------------------------------------------------------------
# Internal helpers
# ------------------------------------------------------------------


def _delete_by_pattern(pattern: str) -> int:
    """Delete all keys matching a glob *pattern* using ``SCAN``.

    Uses ``scan_iter`` (non-blocking cursor-based iteration) instead
    of ``KEYS`` to avoid blocking Redis on large key-spaces.

    Returns:
        Number of keys deleted.
    """
    try:
        client = get_redis()
        if client is None:
            return 0
        count = 0
        keys_batch: list[str] = []
        for key in client.scan_iter(match=pattern, count=100):
            keys_batch.append(key)
            if len(keys_batch) >= 100:
                count += client.delete(*keys_batch)
                keys_batch = []
        if keys_batch:
            count += client.delete(*keys_batch)
        if count > 0:
            logger.debug("Deleted %d keys matching pattern %s", count, pattern)
        return count
    except Exception as e:
        logger.warning(
            "Pattern-based cache invalidation failed for %s: %s",
            pattern,
            e,
        )
        return 0
