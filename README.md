# Revolut X Algorithmic Trading Bot (Python)

Modular Python trading bot for automated market monitoring and order execution on the **Revolut X REST API**, featuring Ed25519 request signing, trend-following strategies, strict risk controls, state persistence, Telegram alerts, and a live Flask dashboard.

## Architecture & Modules

```text
revolut_bot/
├── main.py                  # Entry point: PID lock, Telegram alerts, dashboard & engine startup
├── config.py                # Environment-driven configuration, pairs, strategy & risk parameters
├── api/
│   ├── client.py            # RevolutXClient HTTP wrapper for Revolut X REST endpoints
│   └── signing.py           # Ed25519 cryptographic request signing
├── core/
│   ├── engine.py            # TradingEngine polling loop and signal evaluation
│   ├── orders.py            # OrderManager (paper-trading simulation & live execution)
│   ├── risk.py              # RiskManager (stop-loss, position sizing, daily loss kill-switch)
│   └── persistence.py       # Runtime state persistence (state.json)
├── strategies/
│   ├── base.py              # BaseStrategy abstract interface
│   ├── trend_following.py   # Active SMA crossover trend-following strategy
│   ├── ema_rsi.py           # EMA + RSI strategy
│   └── grid_trading.py      # Grid trading strategy
├── dashboard/
│   ├── app.py               # Flask web dashboard for monitoring balance, state & logs
│   └── templates/index.html # Dashboard UI
├── utils/
│   ├── indicators.py        # Technical indicators (SMA, EMA, RSI)
│   ├── price_provider.py    # Market data / price helpers
│   ├── telegram.py          # Telegram Bot API alert notifications
│   ├── logging.py           # Console and file logging setup (trading_log.txt)
│   └── generate_keys.py     # Ed25519 key-pair generator
├── backtest.py              # Strategy backtesting script
├── audit_log.py             # Trade/log auditing utilities
└── test_*.py                # Unit and integration tests (pytest)
```

## Key Features & Risk Controls

- **Ed25519 Request Signing:** Authenticates API calls using a local private key (`.secrets/private.pem`) and `REVOLUT_API_KEY` loaded from `.env`.
- **Trend-Following Strategy:** Configured in `config.py` with `TrendFollowingStrategy` (fast/slow SMA crossover on 15m candles, polling every 60s).
- **Risk Management (`core/risk.py`):**
  - **3% Stop-Loss** (`STOP_LOSS_PCT = 0.03`) checked on open positions.
  - **Position Sizing Cap** (`MAX_POSITION_PCT = 0.35`) per trade.
  - **Daily Loss Kill-Switch** (`MAX_DAILY_LOSS_PCT = 5.0`) to halt trading if daily losses exceed the threshold.
- **Paper Trading & Persistence:** Runs in `PAPER_TRADING=True` mode by default, persisting portfolio state in `state.json` and recording decisions in `trading_log.txt`.
- **Observability:** Built-in Flask web dashboard (`dashboard/app.py`), Telegram start/stop/trade alerts (`utils/telegram.py`), and single-instance protection via `bot.lock`.

## Tech Stack

- **Language:** Python 3.11+
- **Trading & Data:** `requests`, `pandas`, `numpy`
- **Security & Config:** `cryptography`, `pynacl`, `python-dotenv`
- **Dashboard:** `flask`
- **Quality & CI:** `pytest`, `pytest-cov`, `ruff`, `mypy` (configured in GitHub Actions)

## Setup & Usage

1. **Clone and create a virtual environment:**
   ```bash
   git clone <your-repo-url>
   cd revolut_bot
   python -m venv .venv
   # Windows:
   .venv\Scripts\activate
   # Linux/macOS:
   source .venv/bin/activate
   ```

2. **Install dependencies:**
   ```bash
   pip install -e .[dev]
   ```

3. **Generate Ed25519 keys (first time):**
   ```bash
   python utils/generate_keys.py
   ```
   Place your private key at `.secrets/private.pem` (or set `REVOLUT_PRIVATE_KEY_PATH` in `.env`) and upload the public key to your Revolut X dashboard.

4. **Configure `.env`:**
   Create a `.env` file in the project root:
   ```env
   REVOLUT_API_KEY=your_revolut_x_api_key
   REVOLUT_PRIVATE_KEY_PATH=.secrets/private.pem
   PAPER_TRADING=True
   TELEGRAM_TOKEN=optional_telegram_bot_token
   TELEGRAM_CHAT_ID=optional_telegram_chat_id
   ```

5. **Run the bot:**
   ```bash
   python main.py
   ```

## Testing, Linting & Type Checking

The repository includes a GitHub Actions CI workflow (`.github/workflows/ci.yml`) that runs:

```bash
ruff check .
mypy --strict .
python -m pytest -vv
```

## Disclaimer

This project is intended for educational and software-engineering purposes. Always validate strategies in `PAPER_TRADING=True` mode before connecting live funds.
