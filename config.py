import os
import sys
from utils.logging import get_logger

logger = get_logger("Config")
from dotenv import load_dotenv

load_dotenv()

# ── API Credentials ─────────────────────────────────────────────────────────
API_KEY          = os.getenv("REVOLUT_API_KEY", "PEGA_AQUI_TU_API_KEY_COMPLETA")
from pathlib import Path
PRIVATE_KEY_PATH = os.getenv(
    "REVOLUT_PRIVATE_KEY_PATH",
    str(Path(__file__).resolve().parents[1] / ".secrets" / "private.pem")
)

# ── Telegram Notifications ──────────────────────────────────────────────────
TELEGRAM_TOKEN   = os.getenv("TELEGRAM_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

# VALIDACIÓN CRÍTICA: Detener si no se han configurado las credenciales
if API_KEY == "PEGA_AQUI_TU_API_KEY_COMPLETA" or not API_KEY:
    logger.error("[ERROR CRÍTICO] La REVOLUT_API_KEY no ha sido configurada en el archivo .env")
    logger.error("Por favor, sigue las instrucciones en el archivo .env y vuelve a intentarlo.")
    sys.exit(1)

# ── Trading Settings ─────────────────────────────────────────────────────────
PAPER_TRADING    = os.getenv("PAPER_TRADING", "True").lower() == "true"
# Pair format must match Revolut X API: BASE/QUOTE (e.g. BTC/USD, ETH/USD, SOL/USDC)
TRADING_PAIRS    = ["SOL/USD"]   # Pairs to monitor simultaneously
POLL_INTERVAL    = 60                          # Seconds between each cycle (1 min)

# ── Trend Following Configuration ───────────────────────────────────────────
TREND_CONFIG = {
    "SOL/USD": {
        "sma_fast":   10,     # Period for fast moving average (10m)
        "sma_slow":   30,     # Period for slow moving average (30m)
        "timeframe":  "900",  # timeframe in seconds (900s = 15m)
        "trade_pct":  0.35    # Invest 35% of available balance per trade
    }
}

# ── Risk Management ──────────────────────────────────────────────────────
STOP_LOSS_PCT      = 0.03   # 3%  – close position if loss reaches this level
MAX_POSITION_PCT   = 0.35   # 35% – Allow following the signal with size
MAX_DAILY_LOSS_PCT = 5.0    # 5%  – Kill switch: halt trading for the day if daily loss exceeds this

# ── Paper Trading Seed Balance ───────────────────────────────────────────────
# Solo se usa si no hay un estado previo en state.json
PAPER_INITIAL_BALANCE = 108.0  # USD
