# 🤖 Quantum Alpha Bot — Professional NSE Intraday Trading System

## Architecture Overview

```
Angel One SmartAPI WebSocket
        ↓  Real-time NSE tick stream
   Candle Builder (5-min OHLCV)
        ↓
   ┌────────────────────────────────────────────┐
   │          GAUSSIAN HMM ENGINE               │
   │   Detects: BULL / BEAR / SIDEWAYS          │
   │   Auto-retrains every 24 hours             │
   └───────────────┬────────────────────────────┘
                   ↓  regime + strategy weights
   ┌────────────────────────────────────────────┐
   │          SIGNAL AGGREGATOR                 │
   │  ORB Breakout    (25-35% weight in BULL)   │
   │  Momentum        (30-35% weight in BULL)   │
   │  VWAP Reversal   (20-30% in SIDEWAYS)      │
   │  Quant Factor    (20% multi-factor score)  │
   │  Mean Reversion  (20% in SIDEWAYS only)    │
   └───────────────┬────────────────────────────┘
                   ↓  weighted confidence vote
   ┌────────────────────────────────────────────┐
   │         GLOBAL MARKETS FILTER             │
   │  US Futures + VIX + Gold + Crude + DXY    │
   │  LONG_BIAS / SHORT_BIAS / NEUTRAL          │
   └───────────────┬────────────────────────────┘
                   ↓  trade bias applied
   ┌────────────────────────────────────────────┐
   │           RISK MANAGER                     │
   │  Half-Kelly position sizing                │
   │  ATR-based dynamic SL                      │
   │  3-tier exits: T1(50%) T2(30%) T3(20%)    │
   │  Trailing SL to breakeven after T1         │
   │  Daily loss circuit breaker                │
   └───────────────┬────────────────────────────┘
                   ↓
   Alpha Trader Webhook  →  Broker Order
   Telegram Alert        →  Your Phone
   Strategy Optimizer    →  Weekly self-improvement
   Self-Healer           →  Auto-restart on errors
```

---

## Files

| File | Role |
|---|---|
| `config.py` | ⚙️ All settings — **only file you edit** |
| `main.py` | 🚀 Master controller |
| `core/self_healer.py` | 🔧 Auto-recovery, error retry |
| `core/logger.py` | 📋 Logs + trade CSV |
| `ml/hmm_regime.py` | 🧠 Gaussian HMM regime detection |
| `ml/strategy_optimizer.py` | 📈 Weekly self-optimization |
| `feeds/global_markets.py` | 🌍 US/Asia/Europe market data |
| `strategies/signal_engine.py` | 🎯 5-strategy signal aggregator |
| `risk/risk_manager.py` | 🛡️ Kelly sizing, SL/target monitoring |
| `execution/order_executor.py` | 📤 Alpha Trader webhook |
| `utils/alerts.py` | 📱 Telegram notifications |
| `data_feed.py` | 📡 Angel One WebSocket (copy from v3) |

---

## Setup (5 steps)

### 1. Copy your data_feed.py
```bash
cp path/to/alpha_bot_v3/data_feed.py ./quantum_bot/data_feed.py
```

### 2. Install dependencies
```bash
pip install -r requirements.txt
```

### 3. Get credentials
- **Angel One**: API key, Client ID, MPIN, TOTP secret
- **Alpha Trader**: Webhook URL, API key
- **Telegram**: Bot token (`@BotFather`), Chat ID (`@userinfobot`)

### 4. Fill config.py
```python
ANGEL_API_KEY     = "your_key"
ANGEL_CLIENT_ID   = "your_id"
ANGEL_PASSWORD    = "your_mpin"
ANGEL_TOTP_SECRET = "your_totp"
ALPHA_TRADER_WEBHOOK_URL = "your_url"
TELEGRAM_TOKEN    = "your_token"
TELEGRAM_CHAT_ID  = "your_id"
LIVE_MODE = False   # paper test first!
```

### 5. Run
```bash
cd quantum_bot
python main.py
```

---

## How Each Feature Works

### 🧠 Gaussian HMM Regime Detection
- Trains on 252 days of Nifty 50 daily OHLCV
- Features: log returns, volatility, volume ratio, RSI, MACD, 10-day momentum
- 3 hidden states auto-labeled by mean return (Bear/Sideways/Bull)
- Majority vote over last 5 bars for stability
- Retrains every 24 hours
- **Falls back to rule-based EMA/RSI logic if hmmlearn unavailable**

### 🌍 Global Market Correlation
- Fetches S&P 500 futures, VIX, Gold, Crude, Dollar Index, Nikkei
- Computes weighted sentiment score (-1 to +1)
- VIX high → bearish bias; S&P positive → bullish bias
- Strong dollar → bearish for NSE (FII outflows)
- 30-day rolling correlation with Nifty tracked

### 🎯 Multi-Strategy Signal Aggregator
Each strategy runs independently and votes:
- **ORB Breakout**: Volume-confirmed range break with VWAP filter
- **Momentum**: 10-point scoring (EMA alignment + MACD + Supertrend + Volume)
- **VWAP Reversal**: Deviation from VWAP + RSI extremes
- **Quant Factor**: Multi-timeframe momentum + relative strength score
- **Mean Reversion**: Bollinger Band Z-score (SIDEWAYS regime only)

### 📈 Self-Optimizing Parameters
Weekly optimizer analyses trade history:
- Computes win rate per strategy × regime combination
- Adjusts strategy weights (better performers get more weight)
- Optimizes RSI thresholds, ATR multipliers via grid search
- Uses walk-forward validation

### 🔧 Self-Healing System
- Every function call wrapped in exponential backoff retry
- Max 5 retries with 2^n second delays (1s, 2s, 4s, 8s, 16s)
- Background health monitor checks all components every 60s
- Auto-restarts failed components (WebSocket, API session, etc.)
- Telegram alert on every error + recovery

### 🛡️ Risk Management
- **Half-Kelly sizing**: bet size = confidence-adjusted Kelly fraction × 0.5
- **ATR-based SL**: 1.5× ATR from entry
- **T1**: 1.5× SL distance → exit 50% of position, move SL to breakeven
- **T2**: 2.5× SL distance → exit 30% of position
- **T3**: 4.0× SL distance → exit final 20%
- **Daily loss circuit breaker**: stops all trading at 2% daily loss

---

## Daily Schedule

| Time | Action |
|---|---|
| 9:00 AM | Start, authenticate, fetch global markets, HMM regime |
| 9:10 AM | WebSocket connects — live tick stream |
| 9:15–9:30 | Build ORB levels, seed candles |
| 9:30 AM | Send ORB levels to Telegram |
| 9:30–3:00 | Scan every 5 seconds → signals → orders |
| T1 Hit | 50% exit, SL → breakeven |
| T2 Hit | 30% exit |
| T3 Hit | Final 20% exit |
| 3:00 PM | Hard squareoff |
| 3:15 PM | Daily P&L summary + optimizer run |
| 3:30 PM | EOD swing scan + bot shutdown |

---

## Realistic Expectations

| Metric | Realistic Target |
|---|---|
| Win rate | 55–65% in trending markets |
| R:R | 1:1.5 (T1) up to 1:4 (T3) |
| Monthly return | 3–8% in good conditions |
| Max drawdown | 8–15% |
| Daily target | NOT fixed — markets decide |

**Paper test for at least 4 weeks before going live.**
No system has 100% accuracy. Any claim otherwise is false.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `hmmlearn` not found | `pip install hmmlearn` — falls back to rule-based if unavailable |
| `yfinance` error | Network issue; global markets disabled gracefully |
| Angel One login failed | Check MPIN, TOTP secret, API key activation |
| Orders not placing | Check `order_executor.py _build_payload()` field names |
| HMM predicts wrong regime | Let it retrain on more data (first few weeks may be noisy) |
