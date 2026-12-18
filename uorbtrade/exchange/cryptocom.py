"""Crypto.com exchange subclass"""

import logging

from uorbtrade.exchange import Exchange
from uorbtrade.exchange.exchange_types import FtHas


logger = logging.getLogger(__name__)


class Cryptocom(Exchange):
    """Crypto.com exchange class.
    Contains adjustments needed for Uorbtrade to work with this exchange.
    """

    _ft_has: FtHas = {
        "ohlcv_candle_limit": 300,
    }
