import logging
import pandas as pd
import requests
import sys
from datetime import datetime, timezone
from strategies.trend_following import TrendFollowingStrategy
from config import TREND_CONFIG, PAPER_INITIAL_BALANCE

# Configuration for backtest
SYMBOL = "SOL/USD"
_cfg = TREND_CONFIG[SYMBOL]
SMA_FAST = _cfg["sma_fast"]
SMA_SLOW = _cfg["sma_slow"]
TRADE_PCT = _cfg["trade_pct"]
TIMEFRAME = _cfg["timeframe"]

# Realistic Execution Costs
DEFAULT_FEE_BUY   = 0.0009   # 0.09% (Revolut X standard taker fee)
DEFAULT_FEE_SELL  = 0.0009   # 0.09% (Revolut X standard taker fee)
DEFAULT_SLIPPAGE  = 0.0005   # 0.05% (5 basis points execution slippage)


class BacktestEngine:
    def __init__(
        self,
        df: pd.DataFrame,
        fee_buy: float = DEFAULT_FEE_BUY,
        fee_sell: float = DEFAULT_FEE_SELL,
        slippage: float = DEFAULT_SLIPPAGE,
    ):
        self.df = df
        self.fee_buy = fee_buy
        self.fee_sell = fee_sell
        self.slippage = slippage

        self.initial_balance = float(PAPER_INITIAL_BALANCE or 100.0)
        self.usd_balance = self.initial_balance
        self.holdings_qty = 0.0
        self.holdings_entry = 0.0
        self.holdings_buy_cost = 0.0

        self.total_buys = 0
        self.total_sells = 0
        self.total_fees = 0.0
        self.total_slippage = 0.0
        self.closed_trades = []  # net profit per closed trade

        self.strategy = TrendFollowingStrategy(fast_period=SMA_FAST, slow_period=SMA_SLOW)
        self.balance_history = []

    def run(self):
        print(f"Iniciando Backtest Trend Following con ${self.usd_balance:.2f} sobre {len(self.df)} velas...")
        print(f"Parámetros : SMA_FAST={SMA_FAST}, SMA_SLOW={SMA_SLOW}, TRADE_PCT={TRADE_PCT:.0%}")
        print(f"Costes     : Fee Buy={self.fee_buy:.2%}, Fee Sell={self.fee_sell:.2%}, Slippage={self.slippage:.2%}")

        for i in range(SMA_SLOW + 1, len(self.df)):
            df_slice = self.df.iloc[:i+1]
            price = df_slice.iloc[-1]['close']

            signal = self.strategy.generate_signal(df_slice)
            action = signal.get("action")

            if action == "BUY":
                if self.holdings_qty == 0 and self.usd_balance > 0:
                    budget = self.usd_balance * TRADE_PCT
                    exec_price = price * (1.0 + self.slippage)
                    qty = budget / (exec_price * (1.0 + self.fee_buy))
                    trade_cost = qty * exec_price
                    fee_paid = trade_cost * self.fee_buy
                    total_spent = trade_cost + fee_paid
                    slippage_paid = qty * (exec_price - price)

                    self.usd_balance -= total_spent
                    self.holdings_qty = qty
                    self.holdings_entry = exec_price
                    self.holdings_buy_cost = total_spent

                    self.total_fees += fee_paid
                    self.total_slippage += slippage_paid
                    self.total_buys += 1

            elif action == "SELL":
                if self.holdings_qty > 0:
                    exec_price = price * (1.0 - self.slippage)
                    gross_proceeds = self.holdings_qty * exec_price
                    fee_paid = gross_proceeds * self.fee_sell
                    net_proceeds = gross_proceeds - fee_paid
                    slippage_paid = self.holdings_qty * (price - exec_price)

                    net_trade_profit = net_proceeds - self.holdings_buy_cost
                    self.closed_trades.append(net_trade_profit)

                    self.usd_balance += net_proceeds
                    self.total_fees += fee_paid
                    self.total_slippage += slippage_paid
                    self.total_sells += 1

                    self.holdings_qty = 0.0
                    self.holdings_entry = 0.0
                    self.holdings_buy_cost = 0.0

            # Seguimiento de valor total para Max Drawdown
            total_val_now = self.usd_balance + (self.holdings_qty * price)
            self.balance_history.append(total_val_now)

        # Cierre final al último precio si quedó posición abierta
        final_price = self.df.iloc[-1]['close']
        if self.holdings_qty > 0:
            exec_price = final_price * (1.0 - self.slippage)
            gross = self.holdings_qty * exec_price
            fee = gross * self.fee_sell
            net_val = gross - fee
            slip = self.holdings_qty * (final_price - exec_price)
            self.total_fees += fee
            self.total_slippage += slip
            trade_profit = net_val - self.holdings_buy_cost
            self.closed_trades.append(trade_profit)
            self.usd_balance += net_val
            self.holdings_qty = 0.0
            self.total_sells += 1

        total_val = self.usd_balance
        net_return_usd = total_val - self.initial_balance
        net_return_pct = (net_return_usd / self.initial_balance) * 100.0

        # Max Drawdown
        max_drawdown_pct = 0.0
        peak = self.balance_history[0] if self.balance_history else self.initial_balance
        for val in self.balance_history:
            if val > peak:
                peak = val
            if peak > 0:
                drawdown = (peak - val) / peak * 100.0
                if drawdown > max_drawdown_pct:
                    max_drawdown_pct = drawdown

        # Win Rate & Profit Factor
        winning_trades = [p for p in self.closed_trades if p > 0]
        losing_trades = [p for p in self.closed_trades if p <= 0]
        total_trades = len(self.closed_trades)
        win_rate = (len(winning_trades) / total_trades * 100.0) if total_trades > 0 else 0.0

        gross_gains = sum(winning_trades)
        gross_losses = abs(sum(losing_trades))
        if gross_losses > 0:
            profit_factor = gross_gains / gross_losses
        elif gross_gains > 0:
            profit_factor = float('inf')
        else:
            profit_factor = 0.0

        # Rango de fechas
        first_ts = self.df.iloc[0]['timestamp'] / 1000
        last_ts  = self.df.iloc[-1]['timestamp'] / 1000
        date_from = datetime.fromtimestamp(first_ts, tz=timezone.utc).strftime("%Y-%m-%d")
        date_to   = datetime.fromtimestamp(last_ts,  tz=timezone.utc).strftime("%Y-%m-%d")
        days = round((last_ts - first_ts) / 86400)

        print("\n" + "=" * 62)
        print("                 REPORTE FINAL DEL BACKTEST")
        print("=" * 62)
        print(f"Periodo analizado       : {days} días (de {date_from} a {date_to})")
        print(f"Velas procesadas        : {len(self.df)} ({TIMEFRAME}s / 15m)")
        print(f"Balance inicial         : ${self.initial_balance:.2f} USD")
        print(f"Balance final           : ${total_val:.2f} USD")
        print(f"Retorno neto            : ${net_return_usd:+.2f} USD ({net_return_pct:+.2f}%)")
        print(f"Órdenes BUY ejecutadas  : {self.total_buys}")
        print(f"Órdenes SELL ejecutadas : {self.total_sells}")
        print(f"Total trades cerrados   : {total_trades}")
        print(f"Win Rate                : {win_rate:.2f}% ({len(winning_trades)} ganadores / {len(losing_trades)} perdedores)")
        pf_str = f"{profit_factor:.2f}" if profit_factor != float('inf') else "∞ (Sin pérdidas)"
        print(f"Profit Factor           : {pf_str}")
        print(f"Comisiones pagadas (fee): ${self.total_fees:.2f} USD")
        print(f"Slippage estimado       : ${self.total_slippage:.2f} USD")
        print(f"Max Drawdown            : {max_drawdown_pct:.2f}%")
        print("=" * 62)
        return total_val


def _fetch_binance_paginated(symbol: str, interval: str, total_candles: int) -> list:
    """
    Fetches `total_candles` klines from Binance using paginated requests.
    Binance caps each request at 1000 candles; this function issues multiple
    requests shifting `endTime` backwards to collect the full history.
    """
    BINANCE_MAX_LIMIT = 1000
    all_klines: list = []
    end_time_ms: int | None = None

    remaining = total_candles
    while remaining > 0:
        batch_size = min(remaining, BINANCE_MAX_LIMIT)
        url = (
            f"https://api.binance.com/api/v3/klines"
            f"?symbol={symbol}&interval={interval}&limit={batch_size}"
        )
        if end_time_ms is not None:
            url += f"&endTime={end_time_ms}"

        resp = requests.get(url, timeout=10)
        resp.raise_for_status()
        batch = resp.json()

        if not batch:
            break

        all_klines = batch + all_klines
        end_time_ms = batch[0][0] - 1
        remaining -= len(batch)

        if len(batch) < batch_size:
            break

    all_klines.sort(key=lambda x: x[0])
    seen: set = set()
    unique: list = []
    for k in all_klines:
        if k[0] not in seen:
            seen.add(k[0])
            unique.append(k)

    return unique


def main():
    total_candles = 2880
    print(f"Descargando datos históricos de Binance (SOLUSDT, 15m, {total_candles} velas ~ 30 días)...")
    try:
        klines = _fetch_binance_paginated("SOLUSDT", "15m", total_candles)

        if not klines:
            print("No se recibieron datos de Binance.")
            return

        print(f"Se recibieron {len(klines)} velas de Binance.")
        data = []
        for k in klines:
            data.append([
                k[0],              # timestamp (ms)
                float(k[1]),       # open
                float(k[2]),       # high
                float(k[3]),       # low
                float(k[4]),       # close
                float(k[5])        # volume
            ])

        df = pd.DataFrame(data, columns=["timestamp", "open", "high", "low", "close", "volume"])

        engine = BacktestEngine(df)
        engine.run()

    except Exception as e:
        print(f"Error en backtest: {e}")


if __name__ == "__main__":
    main()
