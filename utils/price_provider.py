# -*- coding: utf-8 -*-
"""Utility for fetching live prices with retry and optional caching.

Provides a simple ``PriceProvider`` class used by ``TradingEngine`` to obtain
mid‑price data from Binance. Retries are handled via ``tenacity`` with a
back‑off strategy. A minimal in‑memory cache (price + timestamp) is kept
for the duration of a tick to avoid duplicate HTTP calls for the same symbol.
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta
from typing import Dict, Tuple

import requests
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

# Type alias for cached entry: (price, fetch_time)
CacheEntry = Tuple[float, datetime]


class PriceProvider:
    """Fetches live mid‑price from Binance with retries.

    Parameters
    ----------
    timeout: int, optional
        HTTP request timeout in seconds (default 5).
    cache_ttl: int, optional
        Seconds a price stays in the in‑memory cache (default 30).
    """

    def __init__(self, timeout: int = 5, cache_ttl: int = 30) -> None:
        self.timeout = timeout
        self.cache_ttl = cache_ttl
        self._cache: Dict[str, CacheEntry] = {}

    def _is_cache_valid(self, symbol: str) -> bool:
        """Return ``True`` if a cached price for *symbol* is still fresh."""
        entry = self._cache.get(symbol)
        if not entry:
            return False
        _, ts = entry
        return (datetime.utcnow() - ts) < timedelta(seconds=self.cache_ttl)

    @retry(
        retry=retry_if_exception_type(requests.RequestException),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=4),
    )
    def _fetch_price(self, binance_symbol: str) -> float:
        """Make a single request to Binance and return the price.

        Raises ``requests.RequestException`` on failure – the ``@retry``
        decorator will retry up to three times with exponential back‑off.
        """
        url = f"https://api.binance.com/api/v3/ticker/price?symbol={binance_symbol}"
        resp = requests.get(url, timeout=self.timeout)
        resp.raise_for_status()
        data = resp.json()
        return float(data["price"])

    def get_price(self, symbol: str) -> float:
        """Return the current price for a ``symbol`` like ``SOL/USD``.

        The symbol is transformed to Binance format (remove ``/`` and replace
        ``USD`` with ``USDT``). Results are cached for ``cache_ttl`` seconds.
        """
        if self._is_cache_valid(symbol):
            return self._cache[symbol][0]
        binance_symbol = symbol.replace("/", "").replace("USD", "USDT")
        price = self._fetch_price(binance_symbol)
        self._cache[symbol] = (price, datetime.utcnow())
        return price
