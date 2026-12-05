import math
from config import STOP_LOSS_PCT, MAX_POSITION_PCT


class RiskManager:
    """
    Centralised risk rules with market precision support.
    """

    def __init__(self):
        # Market metadata: { symbol: { 'base_precision': int, 'quote_precision': int, 'min_size': float } }
        self.market_info = {}

    def set_market_info(self, info: dict) -> None:
        self.market_info = info

    def stop_loss_triggered(
        self,
        entry_price: float,
        current_price: float,
        stop_pct: float = STOP_LOSS_PCT,
    ) -> bool:
        """
        Returns True if the current loss on a long position has reached `stop_pct`.
        Loss is computed as: (entry_price - current_price) / entry_price
        """
        if entry_price <= 0:
            return False
        loss_pct = (entry_price - current_price) / entry_price
        return loss_pct >= stop_pct

    def position_size(
        self,
        symbol_or_balance,
        usdt_balance: float = None,
        price: float = None,
        max_pct: float = None,
    ) -> float:
        """
        Calculates quantity rounded to market requirements.
        Supports both:
          - position_size(symbol, usdt_balance, price, max_pct=...)
          - position_size(usdt_balance, price, max_pct=...)
        """
        if isinstance(symbol_or_balance, (int, float)):
            symbol = "DEFAULT"
            balance = float(symbol_or_balance)
            unit_price = float(usdt_balance) if usdt_balance is not None else 0.0
            pct = max_pct if max_pct is not None else MAX_POSITION_PCT
        else:
            symbol = str(symbol_or_balance)
            balance = float(usdt_balance) if usdt_balance is not None else 0.0
            unit_price = float(price) if price is not None else 0.0
            pct = max_pct if max_pct is not None else MAX_POSITION_PCT

        if unit_price <= 0 or balance <= 0 or pct <= 0:
            return 0.0

        max_usdt = balance * pct
        raw_qty  = max_usdt / unit_price

        # Apply market constraints if available
        meta = self.market_info.get(symbol, {})
        precision = meta.get("base_precision", 8)
        min_size  = meta.get("min_size", 0.000001)

        # Round down to avoid exceeding balance
        qty = math.floor(raw_qty * (10**precision)) / (10**precision)

        if qty < min_size:
            return 0.0
        return qty

    def round_price(self, symbol: str, price: float) -> float:
        meta = self.market_info.get(symbol, {})
        precision = meta.get("quote_precision", 2)
        return round(price, precision)
