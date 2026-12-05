"""
Standalone unit tests for RiskManager and TrendFollowingStrategy.
Run with:  python test_risk.py
No external dependencies beyond the project itself.
"""
import sys, os
sys.path.insert(0, os.path.dirname(__file__))   # Ensure project root is on path

import pandas as pd

# ─── RiskManager tests ────────────────────────────────────────────────────────

from core.risk import RiskManager

rm = RiskManager()

def test_stop_loss_not_triggered():
    # 1% loss — below 3% threshold
    assert not rm.stop_loss_triggered(100.0, 99.0), \
        "FAIL: stop-loss should NOT trigger at 1% loss"
    print("PASS: stop-loss not triggered at 1% loss")

def test_stop_loss_triggered_exactly():
    # Exactly 3% loss
    assert rm.stop_loss_triggered(100.0, 97.0), \
        "FAIL: stop-loss should trigger at exactly 3% loss"
    print("PASS: stop-loss triggered at exactly 3% loss")

def test_stop_loss_triggered_above():
    # 5% loss — above threshold
    assert rm.stop_loss_triggered(100.0, 95.0), \
        "FAIL: stop-loss should trigger at 5% loss"
    print("PASS: stop-loss triggered at 5% loss")

def test_stop_loss_profit():
    # Price went up — no stop-loss
    assert not rm.stop_loss_triggered(100.0, 110.0), \
        "FAIL: stop-loss should NOT trigger when price is higher"
    print("PASS: stop-loss not triggered on profitable position")

def test_position_size():
    # Test explicit max_pct: 10% of 10,000 USDT at price 50,000 = 0.02 BTC
    qty = rm.position_size(10_000.0, 50_000.0, max_pct=0.10)
    expected = 0.02
    assert abs(qty - expected) < 1e-9, f"FAIL: expected {expected}, got {qty}"
    print(f"PASS: position_size = {qty:.6f} (explicit 10% of 10,000 at 50,000)")

    # Test default MAX_POSITION_PCT (0.35): 35% of 10,000 at price 50,000 = 0.07
    qty_default = rm.position_size(10_000.0, 50_000.0)
    expected_default = 0.07
    assert abs(qty_default - expected_default) < 1e-9, f"FAIL: expected {expected_default}, got {qty_default}"
    print(f"PASS: position_size = {qty_default:.6f} (default 35% of 10,000 at 50,000)")

def test_position_size_zero_price():
    qty = rm.position_size(10_000.0, 0.0)
    assert qty == 0.0, "FAIL: position_size should be 0 for zero price"
    print("PASS: position_size returns 0 for invalid price")

def test_position_size_market_precision():
    rm_market = RiskManager()
    rm_market.set_market_info({
        "SOL/USD": {"base_precision": 4, "quote_precision": 2, "min_size": 0.01}
    })
    # 35% of 108 USD = 37.8 USD. At price 84.16 -> 37.8 / 84.16 = 0.4491444867... -> floor to 4 decimals = 0.4491
    qty = rm_market.position_size("SOL/USD", 108.0, 84.16, max_pct=0.35)
    assert qty == 0.4491, f"FAIL: expected 0.4491, got {qty}"
    print(f"PASS: position_size with market precision = {qty} SOL")


# ─── TrendFollowingStrategy tests ───────────────────────────────────────────────

from strategies.trend_following import TrendFollowingStrategy

def _make_ohlc(closes: list) -> pd.DataFrame:
    return pd.DataFrame({
        "open":  closes,
        "high":  [c * 1.01 for c in closes],
        "low":   [c * 0.99 for c in closes],
        "close": closes,
    })

def test_trend_following_not_enough_data():
    strat = TrendFollowingStrategy(fast_period=5, slow_period=10)
    df = _make_ohlc([100.0] * 5)
    sig = strat.generate_signal(df)
    assert sig["action"] == "HOLD", f"FAIL: expected HOLD, got {sig['action']}"
    assert sig["reason"] == "Insufficient data"
    print("PASS: HOLD signal when insufficient data")

def test_trend_following_golden_cross():
    strat = TrendFollowingStrategy(fast_period=3, slow_period=5)
    closes = [100.0, 100.0, 100.0, 100.0, 100.0, 90.0, 80.0, 75.0, 150.0, 155.0]
    df = _make_ohlc(closes)
    sig = strat.generate_signal(df)
    assert sig["action"] == "BUY", f"FAIL: expected BUY, got {sig['action']}: {sig.get('reason')}"
    assert "Golden Cross" in sig["reason"]
    print(f"PASS: BUY signal on Golden Cross | {sig['reason']}")

def test_trend_following_death_cross():
    strat = TrendFollowingStrategy(fast_period=3, slow_period=5)
    closes = [100.0, 100.0, 100.0, 100.0, 100.0, 110.0, 120.0, 125.0, 50.0, 48.0]
    df = _make_ohlc(closes)
    sig = strat.generate_signal(df)
    assert sig["action"] == "SELL", f"FAIL: expected SELL, got {sig['action']}: {sig.get('reason')}"
    assert "Death Cross" in sig["reason"]
    print(f"PASS: SELL signal on Death Cross | {sig['reason']}")

def test_trend_following_no_crossover():
    strat = TrendFollowingStrategy(fast_period=3, slow_period=5)
    closes = [100.0] * 15
    df = _make_ohlc(closes)
    sig = strat.generate_signal(df)
    assert sig["action"] == "HOLD"
    print("PASS: HOLD signal when no crossover")


# ─── Run all ──────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    tests = [
        test_stop_loss_not_triggered,
        test_stop_loss_triggered_exactly,
        test_stop_loss_triggered_above,
        test_stop_loss_profit,
        test_position_size,
        test_position_size_zero_price,
        test_position_size_market_precision,
        test_trend_following_not_enough_data,
        test_trend_following_golden_cross,
        test_trend_following_death_cross,
        test_trend_following_no_crossover,
    ]

    passed, failed = 0, 0
    for test in tests:
        try:
            test()
            passed += 1
        except AssertionError as e:
            print(e)
            failed += 1

    print(f"\n{'='*40}")
    print(f"Results: {passed} passed, {failed} failed")
    if failed:
        sys.exit(1)
