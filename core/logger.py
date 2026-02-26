import sys, io
if hasattr(sys.stdout, 'buffer'):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
"""
logger.py â€” Centralized logging with trade CSV, health logs, error tracking
"""
import logging
import os
import csv
from datetime import datetime
from pathlib import Path

LOG_DIR = Path("logs")
LOG_DIR.mkdir(exist_ok=True)

# â”€â”€ Console + File Logger â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
from config import LOG_LEVEL

logging.basicConfig(
    level=getattr(logging, LOG_LEVEL, logging.INFO),
    format="%(asctime)s | %(levelname)-8s | %(name)-20s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(LOG_DIR / f"bot_{datetime.now().strftime('%Y%m%d')}.log"),
    ]
)

logger = logging.getLogger("QuantumBot")

# â”€â”€ Trade CSV Logger â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
TRADE_CSV = LOG_DIR / f"trades_{datetime.now().strftime('%Y%m%d')}.csv"
TRADE_HEADERS = [
    "timestamp", "symbol", "direction", "strategy",
    "entry", "sl", "t1", "t2", "t3",
    "qty", "risk_amt", "regime", "confidence",
    "global_sentiment", "exit_price", "exit_reason", "pnl", "mode"
]

def _init_csv():
    if not TRADE_CSV.exists():
        with open(TRADE_CSV, "w", newline="") as f:
            csv.DictWriter(f, fieldnames=TRADE_HEADERS).writeheader()

_init_csv()

def log_trade(data: dict):
    """Append a trade record to today's CSV."""
    row = {h: data.get(h, "") for h in TRADE_HEADERS}
    row["timestamp"] = row.get("timestamp") or datetime.now().isoformat()
    with open(TRADE_CSV, "a", newline="") as f:
        csv.DictWriter(f, fieldnames=TRADE_HEADERS).writerow(row)

# â”€â”€ Error tracker â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
ERROR_LOG = LOG_DIR / "errors.log"

def log_error(component: str, error: Exception, context: str = ""):
    msg = f"{datetime.now().isoformat()} | {component} | {type(error).__name__}: {error} | {context}\n"
    with open(ERROR_LOG, "a") as f:
        f.write(msg)
    logger.error(f"[{component}] {error} {context}")

# â”€â”€ Health log â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
HEALTH_LOG = LOG_DIR / "health.log"

def log_health(status: dict):
    with open(HEALTH_LOG, "a") as f:
        f.write(f"{datetime.now().isoformat()} | {status}\n")

