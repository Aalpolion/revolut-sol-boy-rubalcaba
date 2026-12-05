import pandas as pd
from .base import BaseStrategy
from utils.indicators import calculate_ema, calculate_rsi
from config import EMA_SHORT, EMA_LONG, RSI_PERIOD, RSI_OVERBOUGHT, RSI_OVERSOLD

class EmaRsiStrategy(BaseStrategy):
    def __init__(self):
        super().__init__("EMA_RSI_Trend_Follower")

    def generate_signal(self, df: pd.DataFrame) -> dict:
        if len(df) < EMA_LONG:
             return {'action': 'HOLD', 'reason': 'Not enough data'}

        # Calculate Indicators
        # Assuming df has a 'close' column
        closes = df['close']
        df['ema_short'] = calculate_ema(closes, EMA_SHORT)
        df['ema_long'] = calculate_ema(closes, EMA_LONG)
        df['rsi'] = calculate_rsi(closes, RSI_PERIOD)

        # Get latest values (last row)
        current = df.iloc[-1]
        previous = df.iloc[-2] # To check crossovers

        # Logic
        # BUY: Short EMA > Long EMA (Trend Up) AND RSI is not Overbought (Room to grow)
        # SELL: Short EMA < Long EMA (Trend Down) OR RSI Overbought (Profit taking)
        
        # Crossover Check: Did Short cross above Long recently?
        crossover_up = (previous['ema_short'] <= previous['ema_long']) and (current['ema_short'] > current['ema_long'])
        
        # Condition 1: Trend is UP
        trend_up = current['ema_short'] > current['ema_long']
        
        # Condition 2: Check RSI
        rsi_ok_buy = current['rsi'] < RSI_OVERBOUGHT
        rsi_sell_trigger = current['rsi'] > RSI_OVERBOUGHT # or current['rsi'] < RSI_OVERSOLD (Panic sell?) -> Let's stick to trend logic first
        
        if trend_up and rsi_ok_buy:
            # We are in an uptrend. 
            # Ideally we buy exactly on the crossover or if trend is strong. 
            # For this simple bot, let's buy if trend is up and we assume we are not holding (engine handles holding state).
            # But "generate_signal" just says what the chart says.
            return {'action': 'BUY', 'reason': f"EMA Uptrend ({current['ema_short']:.2f} > {current['ema_long']:.2f}) & RSI {current['rsi']:.2f}"}
        
        elif not trend_up:
             return {'action': 'SELL', 'reason': f"EMA Downtrend ({current['ema_short']:.2f} < {current['ema_long']:.2f})"}
        
        return {'action': 'HOLD', 'reason': 'No clear signal'}
