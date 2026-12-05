import logging
import os

def setup_logging(level=logging.INFO, log_file='trading_log.txt'):
    """Configure root logger with a file and console handler.
    Args:
        level: Logging level, default INFO.
        log_file: Path to log file (relative to project root).
    """
    # Ensure directory exists
    log_path = os.path.abspath(log_file)
    os.makedirs(os.path.dirname(log_path), exist_ok=True)
    fmt = '%(asctime)s | %(name)-12s | %(levelname)-8s | %(message)s'
    datefmt = '%Y-%m-%d %H:%M:%S'
    # Clear existing handlers to avoid duplicate logs when re‑run.
    for handler in logging.root.handlers[:]:
        logging.root.removeHandler(handler)
    logging.basicConfig(
        level=level,
        format=fmt,
        datefmt=datefmt,
        handlers=[
            logging.FileHandler(log_path, encoding='utf-8'),
            logging.StreamHandler()
        ]
    )

def get_logger(name: str) -> logging.Logger:
    """Return a named logger."""
    return logging.getLogger(name)
