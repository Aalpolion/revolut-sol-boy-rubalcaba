import logging
import pandas as pd
from .base import BaseStrategy

class TrendFollowingStrategy(BaseStrategy):
    """
    Trend Following strategy using SMA Crossover.
    Fast SMA crossing above Slow SMA = BUY
    Fast SMA crossing below Slow SMA = SELL

    Each signal includes a 'confidence' score (0–1) derived from ATR:
        confidence = 1 - (ATR_current / ATR_avg_20)
    Lower-than-average volatility → higher confidence → larger position.
    """

    ATR_PERIOD     = 14   # periods for ATR calculation
    ATR_AVG_WINDOW = 20   # periods to average ATR over

    def __init__(self, fast_period: int = 9, slow_period: int = 21):
        super().__init__("TREND_Following")
        self.fast_period = fast_period
        self.slow_period = slow_period
        self.logger      = logging.getLogger("TrendStrategy")

    # ── ATR helpers ─────────────────────────────────────────────────────

    @staticmethod
    def _compute_atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
        """Average True Range over *period* candles."""
        high  = df["high"]
        low   = df["low"]
        close = df["close"]

        prev_close = close.shift(1)
        tr = pd.concat([
            high - low,
            (high - prev_close).abs(),
            (low  - prev_close).abs(),
        ], axis=1).max(axis=1)

        return tr.rolling(window=period).mean()

    def _compute_confidence(self, df: pd.DataFrame) -> float:
        """
        confidence = 1 - (ATR_current / ATR_avg_20)

        Clamped to [0.1, 1.0] so we never fully skip a trade and never
        exceed base allocation.
        """
        atr_series = self._compute_atr(df, self.ATR_PERIOD)

        current_atr = atr_series.iloc[-2]           # last *closed* candle
        atr_avg     = atr_series.rolling(self.ATR_AVG_WINDOW).mean().iloc[-2]

        if pd.isna(current_atr) or pd.isna(atr_avg) or atr_avg <= 0:
            return 1.0  # not enough data → full confidence (no scaling)

        raw = 1.0 - (current_atr / atr_avg)
        confidence = max(0.1, min(1.0, raw))

        self.logger.debug(
            f"ATR confidence: current={current_atr:.4f}, "
            f"avg20={atr_avg:.4f}, confidence={confidence:.2f}"
        )
        return round(confidence, 4)

    # ── Signal generation ───────────────────────────────────────────────

    def generate_signal(self, df: pd.DataFrame) -> dict:
        """
        Calculates SMAs and identifies crossovers.
        Expects a DataFrame with 'open', 'high', 'low', 'close' columns.

        Returns dict with keys: action, reason, price, confidence.
        """
        if df is None or len(df) < self.slow_period + 1:
            return {"action": "HOLD", "reason": "Insufficient data", "confidence": 0.0}

        # Calculate SMAs using pandas native rolling
        df = df.copy()
        df['sma_fast'] = df['close'].rolling(window=self.fast_period).mean()
        df['sma_slow'] = df['close'].rolling(window=self.slow_period).mean()

        # The last candle (df.iloc[-1]) is currently open and can repaint.
        # We use the two most recently CLOSED candles to confirm the crossover.
        now  = df.iloc[-2]
        prev = df.iloc[-3]

        fast_now  = now['sma_fast']
        slow_now  = now['sma_slow']
        fast_prev = prev['sma_fast']
        slow_prev = prev['sma_slow']

        # We can still pass the very latest market price for execution cost estimates
        current_price = df.iloc[-1]['close']

        if pd.isna(fast_now) or pd.isna(slow_now) or pd.isna(fast_prev) or pd.isna(slow_prev):
            return {"action": "HOLD", "reason": "Developing averages", "price": current_price, "confidence": 0.0}

        # Compute ATR-based confidence for actionable signals
        confidence = self._compute_confidence(df)

        # Signal logic
        if fast_prev <= slow_prev and fast_now > slow_now:
            return {
                "action":     "BUY",
                "reason":     f"Golden Cross (SMA{self.fast_period} > SMA{self.slow_period})",
                "price":      current_price,
                "confidence": confidence,
            }

        if fast_prev >= slow_prev and fast_now < slow_now:
            return {
                "action":     "SELL",
                "reason":     f"Death Cross (SMA{self.fast_period} < SMA{self.slow_period})",
                "price":      current_price,
                "confidence": confidence,
            }

        return {"action": "HOLD", "reason": "No crossover detected", "price": current_price, "confidence": confidence}

