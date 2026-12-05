from utils.logging import setup_logging, get_logger
import sys
import logging
import os
setup_logging()
import threading
from config import API_KEY, PRIVATE_KEY_PATH, TRADING_PAIRS, PAPER_TRADING, MAX_POSITION_PCT
from api.client import RevolutXClient
from strategies.trend_following import TrendFollowingStrategy
from core.engine import TradingEngine
from utils.telegram import send_alert
from dashboard.app import start_dashboard

LOCK_FILE = "bot.lock"


def acquire_lock() -> None:
    """
    Checks if a lock file exists and if the process recorded in it is still running.
    If so, exits the program. Otherwise, creates/updates the lock file with the current PID.
    """
    if os.path.exists(LOCK_FILE):
        try:
            with open(LOCK_FILE, "r") as f:
                pid_str = f.read().strip()
                if pid_str:
                    old_pid = int(pid_str)
                    # Check if the process is still running.
                    # On Windows, os.kill(pid, 0) checks for process existence.
                    try:
                        os.kill(old_pid, 0)
                        logging.getLogger("Main").info(f"Bot already running (PID: {old_pid}). Exiting.")
                        sys.exit(1)
                    except (OSError, ProcessLookupError):
                        # Process not found, we can proceed.
                        pass
        except (ValueError, IOError):
            # Stale or corrupted lock file, ignore and overwrite.
            pass

    try:
        with open(LOCK_FILE, "w") as f:
            f.write(str(os.getpid()))
    except Exception as e:
        logging.getLogger("Main").error(f"Could not create lock file '{LOCK_FILE}': {e}")
        sys.exit(1)


def release_lock() -> None:
    """
    Deletes the lock file if it exists.
    """
    if os.path.exists(LOCK_FILE):
        try:
            os.remove(LOCK_FILE)
        except Exception:
            pass




def main() -> None:
    setup_logging()
    logger = logging.getLogger("Main")

    logger.info("=" * 60)
    logger.info("Revolut X Trading Bot — Starting Up")
    logger.info(f"Mode        : {'PAPER TRADING' if PAPER_TRADING else '⚠️  LIVE TRADING'}")
    logger.info(f"Pairs       : {TRADING_PAIRS}")
    logger.info(f"Strategy    : Trend Following (SMA)")
    logger.info(f"Stop-loss   : 3%")
    logger.info(f"Max position: {MAX_POSITION_PCT * 100:.0f}% of balance")
    logger.info("=" * 60)

    if not PAPER_TRADING and not API_KEY:
        logger.error("API_KEY is not set in .env and PAPER_TRADING is False. Aborting.")
        return

    try:
        client   = RevolutXClient(API_KEY, PRIVATE_KEY_PATH, paper_trading=PAPER_TRADING)
        strategy = TrendFollowingStrategy()
        engine   = TradingEngine(client, strategy, pairs=TRADING_PAIRS)

        logger.info("Bot ready. Press Ctrl+C to stop.")
        
        balance = engine.order_manager.usd_balance
        send_alert(f"🤖 <b>Bot started</b> | Balance: {balance:.2f} USD")

        engine.run()

    except FileNotFoundError as exc:
        logger.error(f"Key file not found: {exc}")
    except Exception as exc:
        logger.error(f"Critical error: {exc}", exc_info=True)
    finally:
        # Send shutdown alert if we have a balance (from some variable)
        # For simplicity, we can just send a generic message or try to capture engine
        try:
            if 'engine' in locals():
                bal = engine.order_manager.usd_balance
                send_alert(f"🛑 <b>Bot stopped</b> | Balance: {bal:.2f} USD")
            else:
                send_alert("🛑 <b>Bot stopped</b>")
        except:
            pass


if __name__ == "__main__":
    acquire_lock()
    
    # Launch Web Dashboard in a separate thread
    threading.Thread(target=start_dashboard, daemon=True).start()
    
    try:
        main()
    finally:
        release_lock()
