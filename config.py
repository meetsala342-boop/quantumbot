# =============================================================================
#  QUANTUM ALPHA BOT — MASTER CONFIG
#  NSE Live + Global Markets | HMM Regime | Quant Strategies | Self-Healing
#
#  ⚠️  ONLY EDIT THIS FILE — all modules read from here
# =============================================================================

# ── ANGEL ONE (NSE Live Data) ─────────────────────────────────────────────────
ANGEL_API_KEY = "ZDNSqh6R"
ANGEL_CLIENT_ID = "M58430712"
ANGEL_PASSWORD = "Paste it in CMD and press **Enter once.** It will then ask:"           # 4-digit MPIN
ANGEL_TOTP_SECRET = "QAKS22XNAUE4F7COOGUBGJOHEU"    # Base32 TOTP secret

# ── ALPHA TRADER (Order Execution) ────────────────────────────────────────────
ALPHA_TRADER_WEBHOOK_URL = "SKIP"
ALPHA_TRADER_API_KEY = "SKIP"

# ── TELEGRAM ALERTS ───────────────────────────────────────────────────────────
TELEGRAM_TOKEN     = "8791038381:AAE9513I0DoOB-fBWpo8LBX1hPhhD2uoaIU"
TELEGRAM_CHAT_ID = 6736656073

# ── CAPITAL & RISK ────────────────────────────────────────────────────────────
TOTAL_CAPITAL      = 500_000_000    # ₹20,00,000
MAX_RISK_PER_TRADE = 0.015        # 1.5% per trade
MAX_DAILY_LOSS     = 0.02         # 2% daily cap
MAX_POSITIONS      = 6
RISK_REWARD_T1     = 1.5
RISK_REWARD_T2     = 2.5
RISK_REWARD_T3     = 4.0          # Extended target for strong momentum

# ── HMM / REGIME DETECTION ───────────────────────────────────────────────────
HMM_STATES         = 3            # 0=Bear, 1=Sideways, 2=Bull
HMM_LOOKBACK_DAYS  = 252          # 1 year of daily data for training
HMM_RETRAIN_HOURS  = 24           # Retrain every 24 hours

# ── STRATEGY WEIGHTS (auto-adjusted by regime) ────────────────────────────────
# These are base weights — HMM regime overrides them dynamically
STRATEGY_WEIGHTS = {
    "ORB_BREAKOUT":   0.25,
    "MOMENTUM":       0.25,
    "VWAP_REVERSAL":  0.20,
    "QUANT_FACTOR":   0.20,
    "MEAN_REVERSION": 0.10,
}

# ── INTRADAY SETTINGS ─────────────────────────────────────────────────────────
ORB_WINDOW_MINUTES  = 15
INTRADAY_EXIT_TIME  = "15:00"
VWAP_CONFIRM        = True
SL_TRAIL_AFTER_T1   = True
CANDLE_INTERVAL     = "FIVE_MINUTE"

# ── MOMENTUM PARAMETERS ───────────────────────────────────────────────────────
MOMENTUM_LOOKBACK   = 20
RSI_PERIOD          = 14
MACD_FAST           = 12
MACD_SLOW           = 26
MACD_SIGNAL         = 9
ATR_PERIOD          = 14
BOLLINGER_PERIOD    = 20
BOLLINGER_STD       = 2.0
EMA_SHORT           = 9
EMA_MID             = 21
EMA_LONG            = 50
VOLUME_SMA          = 20
SUPERTREND_PERIOD   = 10
SUPERTREND_MULT     = 3.0

# ── QUANT FACTORS ─────────────────────────────────────────────────────────────
MOMENTUM_SCORE_DAYS = [1, 5, 10, 20]   # Multi-timeframe momentum
VOLUME_SURGE_THRESH = 1.5               # 1.5x average = surge
RELATIVE_STRENGTH_NIFTY = True          # Filter by RS vs Nifty

# ── GLOBAL MARKETS (Correlation analysis) ─────────────────────────────────────
GLOBAL_INDICES = {
    "US_FUTURES":    "ES=F",     # S&P 500 Futures
    "DOW_FUTURES":   "YM=F",
    "NASDAQ":        "NQ=F",
    "GOLD":          "GC=F",
    "CRUDE":         "CL=F",
    "VIX":           "^VIX",
    "DOLLAR_INDEX":  "DX-Y.NYB",
    "SGX_NIFTY":     "^NSEI",    # Used as SGX Nifty proxy
    "NIKKEI":        "^N225",
    "HANGSENG":      "^HSI",
    "FTSE":          "^FTSE",
}
GLOBAL_CORRELATION_WINDOW = 30   # Days for correlation matrix
GLOBAL_SENTIMENT_WEIGHT   = 0.3  # How much global markets influence signal

# ── WATCHLISTS ────────────────────────────────────────────────────────────────
INTRADAY_WATCHLIST = [
    "RELIANCE", "TCS", "HDFCBANK", "INFY", "ICICIBANK",
    "SBIN", "BAJFINANCE", "WIPRO", "AXISBANK", "KOTAKBANK",
    "LT", "SUNPHARMA", "TITAN", "ADANIENT", "MARUTI",
    "ULTRACEMCO", "NESTLEIND", "ASIANPAINT", "POWERGRID", "NTPC",
    "TATAMOTORS", "HINDUNILVR", "ITC", "TECHM", "HCLTECH",
    "INDUSINDBK", "DIVISLAB", "DRREDDY", "CIPLA", "BHARTIARTL",
]

SWING_WATCHLIST = [
    "RELIANCE", "TCS", "HDFCBANK", "INFY", "ICICIBANK",
    "SBIN", "BAJFINANCE", "AXISBANK", "KOTAKBANK", "LT",
    "SUNPHARMA", "TITAN", "ADANIENT", "MARUTI", "TATAMOTORS",
    "HINDUNILVR", "ITC", "ONGC", "COALINDIA", "DIVISLAB",
]

# ── MODE ──────────────────────────────────────────────────────────────────────
LIVE_MODE      = False     # ← Set True ONLY after paper testing
LOG_LEVEL      = "INFO"    # DEBUG | INFO | WARNING
PAPER_BALANCE  = 500_000_000  # Starting virtual balance for paper trading

# ── SELF-HEALING ──────────────────────────────────────────────────────────────
MAX_RETRIES         = 5
RETRY_BACKOFF_BASE  = 2    # Exponential: 2^attempt seconds
HEALTH_CHECK_SEC    = 60   # Check system health every 60s
AUTO_RESTART        = True # Auto-restart failed components

# ── STRATEGY OPTIMIZER ────────────────────────────────────────────────────────
OPTIMIZER_ENABLED   = True
OPTIMIZER_LOOKBACK  = 30   # Days of trade history to optimize on
OPTIMIZER_FREQ_DAYS = 7    # Reoptimize weekly

