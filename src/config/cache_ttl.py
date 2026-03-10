"""
Centralized cache TTL configuration.

All cache durations in seconds. Import these constants instead of
hardcoding TTL values across services and routes.
"""

# Real-time market data (fast-changing quotes, prices)
CACHE_TTL_REALTIME = 60  # 1 minute

# Standard API responses (quotes overview, search results)
CACHE_TTL_STANDARD = 300  # 5 minutes

# Analysis results (fundamental, technical, sentiment)
CACHE_TTL_ANALYSIS = 600  # 10 minutes

# Portfolio data (positions, allocations, performance)
CACHE_TTL_PORTFOLIO = 1800  # 30 minutes

# Static/semi-static data (strategies, financial models, FRED series)
CACHE_TTL_STATIC = 3600  # 1 hour

# Reference data (field mappings, provider config)
CACHE_TTL_REFERENCE = 86400  # 24 hours
