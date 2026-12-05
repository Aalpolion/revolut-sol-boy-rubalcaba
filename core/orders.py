import logging
import os
from datetime import datetime, date
from api.client import RevolutXClient
from core.risk import RiskManager
from core.persistence import save_state, load_state
from config import PAPER_TRADING, PAPER_INITIAL_BALANCE, TREND_CONFIG
from utils.telegram import send_alert


class OrderManager:
    """
    Handles simple execution for Trend Following strategy.
    Sells entire position on SELL signal, buys with trade_pct on BUY signal.
    """

    def __init__(self, client: RevolutXClient):
        self.client      = client
        self.paper_mode  = PAPER_TRADING
        self.risk        = RiskManager()
        self.logger      = logging.getLogger("OrderManager")

        self.trend_config = TREND_CONFIG

        state = load_state()
        self.usd_balance: float        = float(state.get("usd_balance", state.get("usdt_balance", PAPER_INITIAL_BALANCE)))
        self.holdings: dict[str, dict] = state.get("holdings", {})
        self.initial_balance: float    = float(state.get("initial_balance", self.usd_balance))
        self.realized_pnl: float       = float(state.get("realized_pnl", 0.0))
        self.daily_start_equity: float = float(state.get("daily_start_equity", self.usd_balance))

        # Daily summary counters
        self._daily_date:    date  = date.today()
        self._daily_buys:    int   = 0
        self._daily_sells:   int   = 0
        self._daily_start_balance: float = self.usd_balance

    def sync_balances(self, pairs: list[str]) -> None:
        if self.paper_mode:
            return

        try:
            balances = self.client.get_balances()
            for acc in balances:
                asset = acc.get("currency") or acc.get("asset")
                bal   = float(acc.get("balance", 0.0))
                if asset in ["USD", "USDT"]:
                    self.usd_balance = bal
                else:
                    for sym in pairs:
                        base = sym.split("/")[0]
                        if asset == base:
                            if sym not in self.holdings and bal > 0:
                                self.holdings[sym] = {"qty": bal, "entry_price": 0.0}
                            elif sym in self.holdings:
                                self.holdings[sym]["qty"] = bal
            self.logger.info(f"Balances synced. USD: {self.usd_balance:.2f}")
            self._persist()
        except Exception as e:
            self.logger.error(f"Failed to sync balances: {e}")

    def _persist(self) -> None:
        state = load_state()
        state["usd_balance"]        = self.usd_balance
        state["holdings"]           = self.holdings
        state["initial_balance"]    = self.initial_balance
        state["realized_pnl"]       = round(self.realized_pnl, 4)
        state["daily_start_equity"] = self.daily_start_equity
        state["last_state_update"]  = datetime.now().isoformat()
        save_state(state)

    def check_stop_loss(self, symbol: str, current_price: float) -> bool:
        if symbol not in self.holdings:
            return False
        entry_price = self.holdings[symbol]["entry_price"]
        if entry_price <= 0:
            return False
        if self.risk.stop_loss_triggered(entry_price, current_price):
            loss_pct = (entry_price - current_price) / entry_price * 100
            self.logger.warning(f"[STOP-LOSS] {symbol} | loss={loss_pct:.2f}%")
            self._close_position(symbol, current_price, reason="Stop-loss triggered")
            return True
        return False

    def _check_daily_summary(self) -> None:
        """Emits a daily summary log at midnight and resets the daily counters."""
        today = date.today()
        if today != self._daily_date:
            pnl = self.usd_balance - self._daily_start_balance
            self.logger.info(
                f"📊 Daily Summary [{self._daily_date}]: "
                f"{self._daily_buys} BUYs, {self._daily_sells} SELLs, "
                f"Net P&L: ${pnl:+.2f}, Balance: ${self.usd_balance:.2f}"
            )
            # Reset for new day
            self._daily_date          = today
            self._daily_buys          = 0
            self._daily_sells         = 0
            self._daily_start_balance = self.usd_balance

    def execute_signal(self, symbol: str, signal: dict) -> None:
        self._check_daily_summary()  # Emit daily summary at midnight
        action        = signal["action"]
        reason        = signal["reason"]
        current_price = signal.get("price", 0.0)
        confidence    = signal.get("confidence", 1.0)
        
        if current_price <= 0:
            return

        if action == "BUY":
            self._handle_buy(symbol, current_price, reason, confidence)
        elif action == "SELL":
            self._handle_sell(symbol, current_price, reason)
        else:
            self.logger.debug(f"[HOLD] {symbol} | {reason} | confidence={confidence:.2f}")

    def _handle_buy(self, symbol: str, price: float, reason: str, confidence: float = 1.0) -> None:
        if symbol in self.holdings:
            return # Already in position
            
        cfg = self.trend_config.get(symbol, {"trade_pct": 0.95})
        base_trade_pct = cfg.get("trade_pct", 0.95)

        # Scale allocation by signal confidence (ATR-based)
        effective_pct = base_trade_pct * confidence
        self.logger.info(
            f"[{symbol}] Confidence={confidence:.2f} → "
            f"trade_pct {base_trade_pct:.0%} × {confidence:.2f} = {effective_pct:.2%}"
        )
        
        quantity = self.risk.position_size(symbol, self.usd_balance, price, max_pct=effective_pct)
        cost     = quantity * price
        
        if quantity <= 0 or cost > self.usd_balance:
            self.logger.warning(f"[BUY SKIPPED] {symbol} — insufficient funds.")
            return

        self.logger.info(f"🚀 BUY SIGNAL: {symbol} @ {price:.2f} | {reason} | confidence={confidence:.2f}")
        if self.paper_mode:
            self.usd_balance -= cost
            self.holdings[symbol] = {"qty": quantity, "entry_price": price}
            self.logger.info(f"[PAPER BUY]  {symbol} | qty={quantity:.6f} | cost={cost:.2f}")
            self._persist()
        else:
            try:
                self.client.place_order(symbol, "BUY", quantity)
                self.holdings[symbol] = {"qty": quantity, "entry_price": price}
                self.logger.info(f"[LIVE BUY]   {symbol} | qty={quantity:.6f}")
                self._persist()
            except Exception as e:
                self.logger.error(f"[BUY FAILED] {symbol} | {e}")
                return  # Don't count failed buys

        self._daily_buys += 1

        send_alert(
            f"🚀 <b>BUY {symbol}</b> @ {price:.2f}\n"
            f"Confidence: {confidence:.0%}\n"
            f"{reason}"
        )

    def _handle_sell(self, symbol: str, price: float, reason: str) -> None:
        if symbol not in self.holdings:
            return # No position to sell
        self.logger.info(f"🔻 SELL SIGNAL: {symbol} @ {price:.2f} | {reason}")
        self._close_position(symbol, price, reason)

    def _close_position(self, symbol: str, price: float, reason: str) -> None:
        position = self.holdings.pop(symbol)
        quantity = position["qty"]
        entry    = position["entry_price"]
        proceeds = quantity * price
        profit   = proceeds - (quantity * entry) if entry > 0 else 0
        
        if self.paper_mode:
            self.usd_balance += proceeds
            self.realized_pnl += profit
            self.logger.info(f"[PAPER SELL] {symbol} | price={price:.2f} | profit={profit:.2f} | balance={self.usd_balance:.2f} | reason: {reason}")
            self._persist()
        else:
            try:
                self.client.place_order(symbol, "SELL", quantity)
                self.realized_pnl += profit
                self.logger.info(f"[LIVE SELL]  {symbol} | price={price:.2f} | reason: {reason}")
                self._persist()
            except Exception as e:
                self.logger.error(f"[SELL FAILED] {symbol} | {e}")
                return  # Don't count failed sells

        self._daily_sells += 1

        send_alert(
            f"🔻 <b>SELL {symbol}</b> @ {price:.2f}\n"
            f"Profit: <b>{profit:.2f} USD</b>\n"
            f"Reason: {reason}"
        )
