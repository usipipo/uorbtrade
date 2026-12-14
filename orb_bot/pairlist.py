from __future__ import annotations

import logging
import re
from abc import ABC, abstractmethod
from typing import Any

import ccxt

logger = logging.getLogger(__name__)


class IPairList(ABC):
    """Interface for pairlist providers."""

    def __init__(self, config: dict, exchange: ccxt.Exchange) -> None:
        self._config = config
        self._exchange = exchange

    @property
    @abstractmethod
    def name(self) -> str:
        """Name of the pairlist provider."""

    @abstractmethod
    def gen_pairlist(self) -> list[str]:
        """Generate the pairlist."""


class StaticPairList(IPairList):
    """Static pairlist from config."""

    name = "StaticPairList"

    def __init__(self, config: dict, exchange: ccxt.Exchange) -> None:
        super().__init__(config, exchange)
        self._pair_whitelist = config.get("exchange", {}).get("pair_whitelist", [])
        self._pair_blacklist = config.get("exchange", {}).get("pair_blacklist", [])

    def gen_pairlist(self) -> list[str]:
        pairlist = self._pair_whitelist.copy()
        # Remove blacklisted pairs
        pairlist = [p for p in pairlist if p not in self._pair_blacklist]
        return pairlist


class VolumePairList(IPairList):
    """Dynamic pairlist based on trading volume."""

    name = "VolumePairList"

    def __init__(self, config: dict, exchange: ccxt.Exchange, pairlist_config: dict) -> None:
        super().__init__(config, exchange)
        self._pairlist_config = pairlist_config
        self._number_assets = pairlist_config.get("number_assets", 30)
        self._min_value = pairlist_config.get("min_value", 0)
        self._max_value = pairlist_config.get("max_value", None)
        self._quote_currency = config.get("exchange", {}).get("stake_currency", "USDC")

    def gen_pairlist(self) -> list[str]:
        """Generate pairlist sorted by volume."""
        # Get all markets and filter by quote currency
        all_markets = self._exchange.markets
        markets = [
            m for m in all_markets.values()
            if m.get("quote") == self._quote_currency
            and m.get("active", True)
            and (m.get("swap", False) or m.get("future", False))
        ]

        pairs = [m["symbol"] for m in markets]

        # Fetch tickers to get volume
        tickers = self._exchange.fetch_tickers(pairs)

        # Sort by volume (quoteVolume or baseVolume * price)
        valid_pairs = []
        for pair, ticker in tickers.items():
            quote_volume = ticker.get("quoteVolume")
            base_volume = ticker.get("baseVolume", 0) or 0
            last_price = ticker.get("last", 0) or ticker.get("close", 0) or 0

            # Calculate volume in quote currency
            if quote_volume is not None:
                volume = quote_volume
            elif base_volume and last_price:
                volume = base_volume * last_price
            else:
                volume = 0

            if self._min_value and volume < self._min_value:
                continue
            if self._max_value is not None and volume > self._max_value:
                continue
            valid_pairs.append((pair, volume))

        # Sort by volume descending
        valid_pairs.sort(key=lambda x: x[1], reverse=True)

        # Limit to number_assets
        return [p for p, _ in valid_pairs[:self._number_assets]]


def expand_pairlist(wildcardpl: list[str], available_pairs: list[str], keep_invalid: bool = False) -> list[str]:
    """
    Expand pairlist potentially containing wildcards based on available markets.
    Similar to freqtrade's expand_pairlist.
    """
    _VALID_PAIR_RE = re.compile(r"[\w:/-]+")
    result = []
    if keep_invalid:
        for pair_wc in wildcardpl:
            try:
                comp = re.compile(pair_wc, re.IGNORECASE)
                result_partial = [pair for pair in available_pairs if comp.fullmatch(pair)]
                result += result_partial or [pair_wc]
            except re.error as err:
                raise ValueError(f"Wildcard error in {pair_wc}, {err}")

        result = [
            element
            for element in result
            if _VALID_PAIR_RE.fullmatch(element) and "_" not in element
        ]
    else:
        for pair_wc in wildcardpl:
            try:
                comp = re.compile(pair_wc, re.IGNORECASE)
                result += [pair for pair in available_pairs if comp.fullmatch(pair)]
            except re.error as err:
                raise ValueError(f"Wildcard error in {pair_wc}, {err}")
    return result


def dynamic_expand_pairlist(config: dict, markets: list[str]) -> list[str]:
    """Expand pairlist with wildcards, similar to freqtrade."""
    return expand_pairlist(config.get("pairs", []), markets)


def load_pairlist(config: dict, exchange: ccxt.Exchange) -> IPairList:
    """Load the configured pairlist provider."""
    pairlists = config.get("exchange", {}).get("pairlists", [])

    if not pairlists:
        # Default to static pairlist
        return StaticPairList(config, exchange)

    # For now, support only first pairlist (can be extended to chain them)
    pl_config = pairlists[0]
    method = pl_config.get("method", "StaticPairList")
    pl_config = pl_config.get("config", {})

    if method == "StaticPairList":
        return StaticPairList(config, exchange)
    elif method == "VolumePairList":
        return VolumePairList(config, exchange, pl_config)
    else:
        logger.warning(f"Unknown pairlist method: {method}, falling back to StaticPairList")
        return StaticPairList(config, exchange)