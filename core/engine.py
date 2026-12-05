import time
import logging
import json
import requests
import pandas as pd
from datetime import datetime, date, timedelta
from api.client import RevolutXClient
from strategies.base import BaseStrategy
from .orders import OrderManager
from .persistence import save_state, load_state
from config import POLL_INTERVAL, TREND_CONFIG, MAX_DAILY_LOSS_PCT
from utils.telegram import send_alert
from utils.price_provider import PriceProvider
from typing import List, Optional


class TradingEngine:
    def __init__(self, client: RevolutXClient, strategy: BaseStrategy, pairs: List[str], price_provider: Optional[PriceProvider] = None) -> None:
        self.client = client
        self.strategy = strategy
        self.pairs = pairs
        self.order_manager = OrderManager(client)
        self.logger = logging.getLogger("Engine")
        self.price_provider = price_provider or PriceProvider()


        self._setup_market_info()
        self.order_manager.sync_balances(pairs)

        # ── Kill-switch state ───────────────────────────────────────────
        self._kill_switch_active = False
        self._kill_switch_date: str | None = None   # "YYYY-MM-DD"
        self._daily_start_equity: float | None = None
        self._load_kill_switch_state()

    def _setup_market_info(self) -> None:
        info_map = {
            "BTC/USD": {"base_precision": 8, "quote_precision": 2, "min_size": 0.00001},
            "ETH/USD": {"base_precision": 8, "quote_precision": 2, "min_size": 0.0001},
            "SOL/USD": {"base_precision": 4, "quote_precision": 2, "min_size": 0.01},
        }
        self.order_manager.risk.set_market_info(info_map)
        self.logger.info("Market info loaded (hardcoded defaults).")

    # ── Kill-switch persistence ─────────────────────────────────────────

    def _load_kill_switch_state(self) -> None:
        """Restore kill-switch fields from state.json on startup."""
        state = load_state()
        ks = state.get("kill_switch", {})
        saved_date = ks.get("date")
        today_str = date.today().isoformat()

        if saved_date == today_str:
            # Same day → honour persisted kill-switch & start equity
            self._kill_switch_active  = ks.get("active", False)
            self._kill_switch_date    = saved_date
            self._daily_start_equity  = ks.get("start_equity")
            if self._kill_switch_active:
                self.logger.warning(
                    "🛑 Kill switch was active from a previous run today — "
                    "trading remains halted."
                )
        else:
            # New day → reset
            self._kill_switch_active  = False
            self._kill_switch_date    = today_str
            self._daily_start_equity  = self._get_current_equity()
            self._save_kill_switch_state()

    def _save_kill_switch_state(self) -> None:
        """Persist kill-switch fields into state.json alongside existing data."""
        state = load_state()
        state["kill_switch"] = {
            "active":       self._kill_switch_active,
            "date":         self._kill_switch_date,
            "start_equity": self._daily_start_equity,
        }
        save_state(state)

    # ── Equity helpers ──────────────────────────────────────────────────

    def _get_current_equity(self) -> float:
        """
        Total equity = USD cash + mark-to-market value of all open positions.
        Uses the last known entry_price as a proxy when live price isn't
        available; during a normal cycle the caller should prefer live prices.
        """
        equity = self.order_manager.usd_balance
        for sym, pos in self.order_manager.holdings.items():
            qty   = pos.get("qty", 0.0)
            price = pos.get("entry_price", 0.0)
            equity += qty * price
        return equity

    def _get_live_equity(self) -> float:
        """
        Equity using live Binance mid prices for open positions.
        Falls back to entry_price if the fetch fails.
        """
        equity = self.order_manager.usd_balance
        for sym, pos in self.order_manager.holdings.items():
            qty = pos.get("qty", 0.0)
            binance_symbol = sym.replace("/", "").replace("USD", "USDT")
            price = pos.get("entry_price", 0.0)  # fallback
            try:
                url  = f"https://api.binance.com/api/v3/ticker/price?symbol={binance_symbol}"
                resp = requests.get(url, timeout=5)
                if resp.ok:
                    price = float(resp.json()["price"])
            except Exception:
                pass  # use entry_price fallback
            equity += qty * price
        return equity

    # ── Kill-switch check ───────────────────────────────────────────────

    def _check_kill_switch(self) -> bool:
        """
        Evaluate daily P&L at the start of every cycle.

        Returns True if the engine must skip this cycle (kill switch active).
        """
        today_str = date.today().isoformat()

        # ── New day? Reset kill switch ──────────────────────────────────
        if self._kill_switch_date != today_str:
            self._kill_switch_active = False
            self._kill_switch_date   = today_str
            self._daily_start_equity = self._get_live_equity()
            self._save_kill_switch_state()
            self.logger.info(
                f"📅 New trading day | Start equity: "
                f"${self._daily_start_equity:.2f}"
            )

        # ── Already triggered today? Sleep until midnight ───────────────
        if self._kill_switch_active:
            self._sleep_until_midnight()
            return True

        # ── Calculate intraday P&L ──────────────────────────────────────
        current_equity = self._get_live_equity()
        start_equity   = self._daily_start_equity or current_equity

        if start_equity <= 0:
            return False

        daily_pnl_pct = ((current_equity - start_equity) / start_equity) * 100.0

        self.logger.info(
            f"💰 Daily P&L: {daily_pnl_pct:+.2f}% "
            f"(${current_equity - start_equity:+.2f}) | "
            f"Equity: ${current_equity:.2f}"
        )

        # ── Trigger kill switch if loss exceeds threshold ───────────────
        if daily_pnl_pct <= -MAX_DAILY_LOSS_PCT:
            self._kill_switch_active = True
            self._save_kill_switch_state()

            msg = (
                f"🛑 KILL SWITCH ACTIVATED | Daily P&L: {daily_pnl_pct:+.2f}% "
                f"(threshold: -{MAX_DAILY_LOSS_PCT}%) | "
                f"Trading halted until midnight."
            )
            self.logger.critical(msg)
            send_alert(f"🛑 <b>KILL SWITCH ACTIVATED</b>\n"
                       f"Daily P&L: {daily_pnl_pct:+.2f}%\n"
                       f"Threshold: -{MAX_DAILY_LOSS_PCT}%\n"
                       f"Trading halted until midnight.")

            self._sleep_until_midnight()
            return True

        return False

    def _sleep_until_midnight(self) -> None:
        """Sleep until the start of the next calendar day."""
        now      = datetime.now()
        tomorrow = datetime.combine(now.date() + timedelta(days=1), datetime.min.time())
        seconds  = (tomorrow - now).total_seconds()
        self.logger.info(
            f"💤 Kill switch active — sleeping {seconds:.0f}s until midnight..."
        )
        time.sleep(seconds)

    # ── Main loop ───────────────────────────────────────────────────────

    def run(self) -> None:
        self.logger.info(
            f"Engine started | pairs={self.pairs} | "
            f"strategy={self.strategy.name} | interval={POLL_INTERVAL}s"
        )
        while True:
            try:
                self.run_once()
            except KeyboardInterrupt:
                self.logger.info("Engine stopped by user (Ctrl+C).")
                break
            except Exception as exc:
                self.logger.error(f"Unexpected engine error: {exc}", exc_info=True)
                time.sleep(10)
            self._sleep_until_next_cycle()

    def run_once(self) -> None:
        """Execute a single engine cycle (public entry point for run() and tests)."""
        self._tick()

    def _tick(self) -> None:
        self.logger.info("-" * 60)
        self.logger.info("New cycle starting...")

        # ── Kill-switch gate ────────────────────────────────────────────
        if self._check_kill_switch():
            return

        for symbol in self.pairs:
            try:
                self._process_symbol(symbol)
            except Exception as exc:
                self.logger.error(f"[{symbol}] Error during processing: {exc}")
        self.logger.info(
            f"Cycle complete. Balance: {self.order_manager.usd_balance:.2f} USD"
        )

    def _fetch_binance_candles(
        self,
        symbol: str,
        binance_symbol: str,
        interval: str,
        limit: int = 50,
        min_candles: int = 30,
    ) -> pd.DataFrame | None:
        """Fetch candles from Binance with up to 3 retries on network errors (timeout, 429)."""
        url = (f"https://api.binance.com/api/v3/klines"
               f"?symbol={binance_symbol}&interval={interval}&limit={limit}")
        max_retries = 3
        retry_delay = 5  # seconds between retries

        for attempt in range(1, max_retries + 1):
            try:
                resp = requests.get(url, timeout=10)
                if resp.status_code == 429:
                    raise requests.exceptions.RequestException(f"Rate limited (HTTP 429)")
                resp.raise_for_status()
                klines = resp.json()

                if not klines or len(klines) < min_candles:
                    self.logger.warning(
                        f"[{symbol}] Insufficient {interval} data from Binance "
                        f"({len(klines) if klines else 0}/{min_candles} candles)."
                    )
                    return None

                data = []
                for k in klines:
                    data.append([
                        k[0],
                        float(k[1]),
                        float(k[2]),
                        float(k[3]),
                        float(k[4]),
                        float(k[5])
                    ])
                return pd.DataFrame(data, columns=["timestamp", "open", "high", "low", "close", "volume"])

            except (requests.exceptions.Timeout, requests.exceptions.ConnectionError,
                    requests.exceptions.RequestException) as e:
                if attempt < max_retries:
                    self.logger.warning(
                        f"[{symbol}] Binance {interval} fetch attempt {attempt}/{max_retries} "
                        f"failed: {e}. Retrying in {retry_delay}s..."
                    )
                    time.sleep(retry_delay)
                else:
                    self.logger.error(
                        f"[{symbol}] Binance {interval} candle fetch failed "
                        f"after {max_retries} attempts: {e}"
                    )
                    return None
            except Exception as e:
                self.logger.error(f"[{symbol}] Binance {interval} candle fetch failed (non-retryable): {e}")
                return None

    # ── Higher-timeframe trend filter ───────────────────────────────────

    HTF_SMA_PERIOD = 50   # SMA period on 1h candles for trend confirmation

    def _is_htf_bullish(self, symbol: str, binance_symbol: str) -> bool | None:
        """
        Check the 1-hour trend: bullish when price > SMA_50 on the 1h chart.

        Returns:
            True  → 1h trend is bullish (price > SMA_50_1h)
            False → 1h trend is bearish
            None  → unable to determine (data unavailable)
        """
        # Need at least SMA_50 + 1 candles; request a few extra for safety
        df_1h = self._fetch_binance_candles(
            symbol, binance_symbol, interval="1h",
            limit=self.HTF_SMA_PERIOD + 5,
            min_candles=self.HTF_SMA_PERIOD + 1,
        )
        if df_1h is None:
            return None

        sma_50 = df_1h["close"].rolling(window=self.HTF_SMA_PERIOD).mean().iloc[-1]
        price  = df_1h.iloc[-1]["close"]

        if pd.isna(sma_50):
            self.logger.warning(f"[{symbol}] 1h SMA_50 not yet available.")
            return None

        bullish = price > sma_50
        self.logger.info(
            f"[{symbol}] 1h trend: price={price:.2f} vs SMA50={sma_50:.2f} → "
            f"{'📈 BULLISH' if bullish else '📉 BEARISH'}"
        )
        return bullish

    # ── Per-symbol processing (multi-timeframe) ─────────────────────────

    def _process_symbol(self, symbol: str) -> None:
        cfg = TREND_CONFIG.get(symbol)
        if not cfg:
            return

        timeframe_secs = cfg.get("timeframe", "900")
        # Convert seconds back to Binance interval (e.g., 900 -> 15m)
        interval = "15m" if timeframe_secs == "900" else "5m"

        binance_symbol = symbol.replace("/", "").replace("USD", "USDT")

        # 1. Fetch 15m candles (primary signal timeframe)
        df_15m = self._fetch_binance_candles(symbol, binance_symbol, interval)
        if df_15m is None:
            return

        price = df_15m.iloc[-1]["close"]
        self.logger.info(f"[{symbol}] Binance Price (15m): {price:.2f}")

        # 2. Check stop loss before signal
        stopped = self.order_manager.check_stop_loss(symbol, price)
        if stopped:
            return

        # 3. Generate signal on 15m chart
        signal = self.strategy.generate_signal(df_15m)

        # 4. Multi-timeframe gate: BUY only if 1h trend is bullish
        if signal["action"] == "BUY":
            htf_bullish = self._is_htf_bullish(symbol, binance_symbol)

            if htf_bullish is None:
                self.logger.warning(
                    f"[{symbol}] BUY signal on 15m but 1h data unavailable — "
                    f"skipping BUY (conservative)."
                )
                signal = {
                    "action":     "HOLD",
                    "reason":     "BUY blocked: 1h trend data unavailable",
                    "price":      signal.get("price", price),
                    "confidence": signal.get("confidence", 0.0),
                }
            elif not htf_bullish:
                self.logger.info(
                    f"[{symbol}] ❌ BUY blocked by 1h trend filter "
                    f"(price below SMA_50_1h)."
                )
                signal = {
                    "action":     "HOLD",
                    "reason":     f"BUY blocked: 1h trend BEARISH (price < SMA50_1h)",
                    "price":      signal.get("price", price),
                    "confidence": signal.get("confidence", 0.0),
                }
            else:
                self.logger.info(
                    f"[{symbol}] ✅ BUY confirmed by 1h trend (price > SMA_50_1h)."
                )

        # 5. Execute (BUY passes only if 1h confirmed; SELL always passes)
        self.order_manager.execute_signal(symbol, signal)

    def _sleep_until_next_cycle(self) -> None:
        self.logger.info(f"Sleeping {POLL_INTERVAL}s until next cycle...")
        time.sleep(POLL_INTERVAL)

