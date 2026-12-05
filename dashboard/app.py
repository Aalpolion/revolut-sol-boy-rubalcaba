import os
import sys
import json
import re
from datetime import datetime
from flask import Flask, render_template, jsonify

# ─── Ensure project root is on sys.path so imports resolve ───────────────────
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from api.client import RevolutXClient
from config import API_KEY, PRIVATE_KEY_PATH, PAPER_TRADING

app = Flask(__name__)

# ─── File paths ───────────────────────────────────────────────────────────────
STATE_FILE      = os.path.join(BASE_DIR, "state.json")
LOG_FILE        = os.path.join(BASE_DIR, "trading_log.txt")
INITIAL_BALANCE = 108.0   # reference value for colour coding

# ─── Lazy Revolut client (singleton) ─────────────────────────────────────────
_revolut_client: RevolutXClient | None = None

def get_revolut_client() -> RevolutXClient | None:
    """Create a singleton client respecting PAPER_TRADING.

    * In **paper mode** (`PAPER_TRADING` is ``True``) we do **not** attempt to
      load a private key – the client is created with ``paper_trading=True``
      and an empty ``private_key_path``.
    * If the key file does not exist on disk we also treat it as paper mode
      and return ``None`` so the dashboard can display a clean "Paper mode"
      state without raising ``PermissionError`` or ``FileNotFoundError``.
    """
    global _revolut_client
    if _revolut_client is None:
        if PAPER_TRADING:
            # Paper mode – no real client needed.
            _revolut_client = None
        else:
            # Live mode – ensure the key file exists before passing it.
            if not os.path.exists(PRIVATE_KEY_PATH):
                # Missing key – fallback to paper mode behaviour.
                _revolut_client = None
            else:
                try:
                    _revolut_client = RevolutXClient(
                        api_key=API_KEY,
                        private_key_path=PRIVATE_KEY_PATH,
                        paper_trading=False,
                    )
                except Exception:
                    # Any init error – treat as unavailable.
                    _revolut_client = None
    return _revolut_client



# ─── Data helpers ─────────────────────────────────────────────────────────────

def get_state() -> dict:
    """Load state.json safely."""
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"usd_balance": INITIAL_BALANCE, "holdings": {}}


def parse_log_for_dashboard(n_trades: int = 10) -> dict:
    """
    Scan trading_log.txt (from the end) to extract:
      - last_action     : BUY / SELL / HOLD  + timestamp
      - sol_price       : most recent SOL price from any log line
      - trades          : last n_trades PAPER BUY/SELL lines
    """
    result = {
        "last_action":      "HOLD",
        "last_action_time": "—",
        "sol_price":        None,
        "trades":           [],
    }

    price_pattern = re.compile(r'\[SOL/USD\] Binance Price: ([\d.]+)')

    try:
        with open(LOG_FILE, "r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
    except Exception:
        return result

    trades           = []
    last_action_line = None

    for raw in reversed(lines):
        line = raw.strip()

        # Latest SOL price
        m = price_pattern.search(line)
        if m and result["sol_price"] is None:
            result["sol_price"] = float(m.group(1))

        # Last explicit BUY/SELL signal
        if ("BUY SIGNAL" in line or "SELL SIGNAL" in line) and last_action_line is None:
            ts_m = re.match(r'(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})', line)
            if ts_m:
                last_action_line           = line
                result["last_action_time"] = ts_m.group(1)
                result["last_action"]      = "BUY" if "BUY SIGNAL" in line else "SELL"

        # Collect PAPER BUY / PAPER SELL trade records
        if "[PAPER BUY]" in line or "[PAPER SELL]" in line:
            ts_m    = re.match(r'(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})', line)
            side    = "BUY" if "[PAPER BUY]" in line else "SELL"
            price_m = re.search(r'(?:cost|price)=([\d.]+)', line)
            qty_m   = re.search(r'qty=([\d.]+)',            line)
            prof_m  = re.search(r'profit=([-\d.]+)',        line)
            trades.append({
                "time":   ts_m.group(1) if ts_m else "?",
                "side":   side,
                "price":  float(price_m.group(1)) if price_m else 0.0,
                "qty":    float(qty_m.group(1))   if qty_m   else 0.0,
                "profit": float(prof_m.group(1))  if prof_m  else None,
            })
            if len(trades) >= n_trades:
                break

        # Stop scanning once we have everything we need
        if result["sol_price"] and len(trades) >= n_trades and last_action_line:
            break

    # If no explicit signal found, use HOLD + latest timestamp from any line
    if last_action_line is None:
        for raw in reversed(lines):
            ts_m = re.match(r'(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})', raw.strip())
            if ts_m:
                result["last_action_time"] = ts_m.group(1)
                break

    result["trades"] = list(reversed(trades))   # chronological order
    return result


def _normalize_balances(raw) -> list[dict]:
    """
    Normalize whatever Revolut X returns from /api/1.0/balances into a
    flat list of {"currency": str, "balance": float, "available": float}.

    The API can return:
      - A list of account objects
      - A dict with a "data" key containing a list
      - A dict with currency keys mapping to amounts
    """
    # Unwrap {"data": [...]} envelope
    if isinstance(raw, dict):
        raw = raw.get("data", raw)

    # If still a dict (e.g. {"USD": 100.0, "SOL": 1.5}) convert to list
    if isinstance(raw, dict):
        return [
            {"currency": k, "balance": float(v), "available": float(v)}
            for k, v in raw.items()
        ]

    if not isinstance(raw, list):
        return []

    out = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        currency = (
            item.get("currency")
            or item.get("asset")
            or item.get("coin")
            or "?"
        )
        balance   = float(item.get("balance",   item.get("total",     0.0)))
        available = float(item.get("available", item.get("free",      balance)))
        if balance == 0.0 and available == 0.0:
            continue          # skip zero balances
        out.append({"currency": currency, "balance": balance, "available": available})
    return out


def _fetch_sol_price_for_portfolio() -> float | None:
    """Try to get a live SOL price from the log (fast, no API call needed)."""
    try:
        pattern = re.compile(r'\[SOL/USD\] Binance Price: ([\d.]+)')
        with open(LOG_FILE, "r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
        for raw in reversed(lines):
            m = pattern.search(raw)
            if m:
                return float(m.group(1))
    except Exception:
        pass
    return None


# ─── Approximate USD prices for common coins (fallback when no live price) ───
# These are only used for the "Valor" column rough estimate.
_PRICE_MAP_FALLBACK = {
    "SOL":  90.0,
    "BTC":  70000.0,
    "ETH":  2000.0,
    "USD":  1.0,
    "USDT": 1.0,
    "USDC": 1.0,
    "EUR":  1.08,
    "GBP":  1.27,
}


# ─── Routes ───────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    state    = get_state()
    log_data = parse_log_for_dashboard(n_trades=10)

    usd_balance = state.get("usd_balance", INITIAL_BALANCE)
    holdings    = state.get("holdings", {})

    sol_price = log_data["sol_price"]
    if sol_price is None and "SOL/USD" in holdings:
        sol_price = holdings["SOL/USD"].get("entry_price", 0.0)

    sol_qty    = holdings.get("SOL/USD", {}).get("qty", 0.0)
    sol_entry  = holdings.get("SOL/USD", {}).get("entry_price", 0.0)
    total_value = usd_balance + (sol_qty * (sol_price or 0))

    balance_up = usd_balance >= INITIAL_BALANCE
    now_str    = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    return render_template(
        "index.html",
        usd_balance      = usd_balance,
        balance_up       = balance_up,
        initial_balance  = INITIAL_BALANCE,
        total_value      = total_value,
        sol_price        = sol_price,
        sol_qty          = sol_qty,
        sol_entry        = sol_entry,
        last_action      = log_data["last_action"],
        last_action_time = log_data["last_action_time"],
        trades           = log_data["trades"],
        now_str          = now_str,
    )


@app.route("/api/portfolio")
def api_portfolio():
    """Read‑only: fetch real Revolut X balances.
    If the client cannot be instantiated (paper mode or missing key) we return
    a JSON indicating that live data is unavailable.
    """
    client = get_revolut_client()
    if client is None:
        return jsonify({"ok": False, "error": "Paper mode – no live portfolio available"}), 200
    try:
        raw = client.get_balances()
        items = _normalize_balances(raw)
        # Enrich with approximate USD value using the SOL price from log (free, no extra API call)
        sol_price_live = _fetch_sol_price_for_portfolio()
        enriched = []
        total_usd = 0.0
        for item in items:
            ccy = item["currency"].upper()
            bal = item["balance"]
            if ccy == "SOL" and sol_price_live:
                price_usd = sol_price_live
            else:
                price_usd = _PRICE_MAP_FALLBACK.get(ccy, 0.0)
            value_usd = bal * price_usd
            total_usd += value_usd
            enriched.append({
                "currency": ccy,
                "balance": round(bal, 8),
                "available": round(item["available"], 8),
                "price_usd": round(price_usd, 4),
                "value_usd": round(value_usd, 2),
            })
        enriched.sort(key=lambda x: x["value_usd"], reverse=True)
        return jsonify({
            "ok": True,
            "balances": enriched,
            "total_usd": round(total_usd, 2),
            "fetched_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        })
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 200
        # 200 so the JS fetch() doesn't treat it as a network error


# ─── Entry point ──────────────────────────────────────────────────────────────

def start_dashboard():
    app.run(host="0.0.0.0", port=5000, debug=False, use_reloader=False)

if __name__ == "__main__":
    start_dashboard()
