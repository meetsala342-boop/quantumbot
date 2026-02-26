import sys
import io
import os
os.environ['PYTHONIOENCODING'] = 'utf-8'
if hasattr(sys.stdout, 'buffer'):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
if hasattr(sys.stderr, 'buffer'):
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')
import schedule
import time
import csv
import threading
from datetime import datetime, time as dtime
from pathlib import Path
from security import initialize_security, TradeGuard
from config import (
    INTRADAY_WATCHLIST, SWING_WATCHLIST, LIVE_MODE,
    INTRADAY_EXIT_TIME, HEALTH_CHECK_SEC, OPTIMIZER_ENABLED,
    HMM_RETRAIN_HOURS
)
from core.logger import logger, log_error
from core.self_healer import SelfHealer
from ml.hmm_regime import GaussianHMMRegime
from ml.strategy_optimizer import StrategyOptimizer
from feeds.global_markets import GlobalMarketAnalyzer
from strategies.signal_engine import SignalAggregator
from risk.risk_manager import RiskManager
from execution.order_executor import OrderExecutor
from utils.alerts import (
    alert_startup, alert_regime_change, alert_signal, alert_exit,
    alert_orb_levels, alert_daily_summary, alert_daily_loss_hit,
    alert_error, alert_health, alert_global_markets,
    alert_swing_setups
)

# â”€â”€ Try importing Angel One data feed (uses your existing data_feed.py) â”€â”€â”€â”€â”€â”€â”€â”€
try:
    from data_feed import LiveFeed, fetch_daily_candles, fetch_5min_today
    ANGEL_AVAILABLE = True
    logger.info("Angel One SmartAPI feed loaded.")
except ImportError:
    ANGEL_AVAILABLE = False
    logger.warning("data_feed.py not found â€” running in DEMO mode with synthetic data.")
    # Demo stubs
    class LiveFeed:
        def __init__(self, symbols): self.symbols = symbols; self._candles = {}
        def seed_from_rest(self): pass
        def start(self): pass
        def stop(self): pass
        def get_ltp(self, sym): import random; return 1000 + random.uniform(-50, 50)
        def get_candles(self, sym, n=100):
            import pandas as pd, numpy as np
            if sym not in self._candles:
                idx = pd.date_range("2024-01-01 09:15", periods=200, freq="5min")
                base = 1000
                closes = base + np.cumsum(np.random.randn(200) * 5)
                self._candles[sym] = pd.DataFrame({
                    "open":   closes - np.abs(np.random.randn(200)*2),
                    "high":   closes + np.abs(np.random.randn(200)*3),
                    "low":    closes - np.abs(np.random.randn(200)*3),
                    "close":  closes,
                    "volume": np.random.randint(100000, 500000, 200).astype(float),
                }, index=idx)
            return self._candles[sym].tail(n).copy()
        def is_ws_connected(self): return True

    def fetch_daily_candles(sym, days=60, exchange="NSE"):
        import pandas as pd, numpy as np
        idx = pd.date_range(end="2024-12-31", periods=days, freq="B")
        closes = 18000 + np.cumsum(np.random.randn(days) * 100)
        return pd.DataFrame({"open": closes*0.99, "high": closes*1.01,
                              "low": closes*0.98, "close": closes,
                              "volume": np.random.randint(5e8, 2e9, days).astype(float)}, index=idx)

    def fetch_5min_today(sym): return LiveFeed([]).get_candles(sym)


# â”€â”€ Globals â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
ALL_SYMBOLS = list(set(INTRADAY_WATCHLIST + SWING_WATCHLIST))

# Core components
healer    = SelfHealer()
hmm       = GaussianHMMRegime()
optimizer = StrategyOptimizer()
global_mkt = GlobalMarketAnalyzer()
signals   = SignalAggregator()
risk      = RiskManager()
executor  = OrderExecutor(risk)
feed      = LiveFeed(ALL_SYMBOLS)

RUNNING         = True
current_regime  = "SIDEWAYS"
regime_weights  = {}
prev_regime     = "SIDEWAYS"


# â”€â”€ Helpers â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def now_time():
    return datetime.now().time()

def is_market_open():
    return dtime(9, 15) <= now_time() <= dtime(15, 30)

def is_orb_window():
    return dtime(9, 15) <= now_time() <= dtime(9, 30)

def is_past_exit_time():
    h, m = map(int, INTRADAY_EXIT_TIME.split(":"))
    return now_time() >= dtime(h, m)


# â”€â”€ HMM Regime Detection â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def update_regime():
    global current_regime, regime_weights, prev_regime
    try:
        nifty_df = healer.safe_call("HMM.DataFetch",
                    fetch_daily_candles, "Nifty 50", 252,
                    fallback=None)
        if nifty_df is None or nifty_df.empty:
            return

        if hmm.should_retrain():
            healer.safe_call("HMM.Train", hmm.fit, nifty_df)

        new_regime, confidence = hmm.predict_current(nifty_df)
        regime_weights = hmm.get_strategy_weights(new_regime)

        if new_regime != current_regime:
            logger.info(f"Regime change: {current_regime} â†’ {new_regime} ({confidence*100:.0f}%)")
            alert_regime_change(current_regime, new_regime, confidence)
            prev_regime = current_regime

        current_regime = new_regime
        summary = hmm.get_regime_summary()
        logger.info(f"Regime: {summary['label']}")

    except Exception as e:
        log_error("update_regime", e)


# â”€â”€ Intraday Loop â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def intraday_loop():
    global current_regime, regime_weights

    if not is_market_open():
        return

    # Refresh global markets periodically
    if global_mkt.needs_refresh():
        global_mkt.refresh()

    global_bias = global_mkt.get_trade_bias()

    # LTP map
    ltp_map = {}
    for sym in INTRADAY_WATCHLIST:
        ltp = healer.safe_call(f"Feed.LTP.{sym}", feed.get_ltp, sym)
        if ltp:
            ltp_map[sym] = ltp

    # 1. Monitor exits for all positions
    exits = risk.check_exits(ltp_map)
    for ex in exits:
        sym       = ex["symbol"]
        exit_px   = ex["exit_price"]
        reason    = ex["reason"]
        portion   = ex["portion"]
        pos       = risk.positions.get(sym)

        if pos:
            if portion == "T1":
                qty = pos.partial_qty
            elif portion == "T2":
                qty = pos.t2_qty
            else:
                qty = pos.qty

            healer.safe_call("Executor.Exit",
                executor.place_partial_exit if ex["partial"] else executor.place_exit,
                sym, exit_px, qty, portion, pos.direction)

            pnl = (exit_px - pos.entry) * qty if pos.direction == "LONG" else \
                  (pos.entry - exit_px) * qty
            alert_exit(sym, exit_px, reason, pnl, portion)
            risk.close_position(sym, exit_px, reason,
                                  partial=ex["partial"], portion=portion)

        if risk.is_daily_loss_hit():
            summary = risk.daily_summary()
            alert_daily_loss_hit(abs(risk.daily_pnl), risk.daily_loss_cap)
            logger.critical("DAILY LOSS LIMIT HIT â€” trading suspended.")
            return

    # 2. EOD hard squareoff
    if is_past_exit_time():
        logger.info("EOD squareoff triggered.")
        healer.safe_call("Executor.SquareOff", executor.squareoff_all, ltp_map)
        return

    # 3. During ORB window â€” build ranges only
    if is_orb_window():
        for sym in INTRADAY_WATCHLIST:
            df = healer.safe_call(f"Feed.Candles.{sym}", feed.get_candles, sym, 30)
            if df is not None and not df.empty:
                signals.update_orb(sym, df)
            orb = signals.orb._orb_cache.get(sym)
            if orb:
                alert_orb_levels(sym, orb["high"], orb["low"])
        return

    # 4. Post-ORB signal scan
    can, reason = risk.can_trade()
    if not can:
        logger.debug(f"Trade blocked: {reason}")
        return

    nifty_df = None
    try:
        nifty_df = feed.get_candles("Nifty 50", 60) if "Nifty 50" in ALL_SYMBOLS else None
    except Exception:
        pass

    for sym in INTRADAY_WATCHLIST:
        if sym in risk.positions:
            continue   # Already have a position

        df = healer.safe_call(f"Feed.Candles.{sym}", feed.get_candles, sym, 100)
        if df is None or df.empty or len(df) < 30:
            continue

        sig = healer.safe_call(
            f"Signal.{sym}",
            signals.scan_all,
            sym, df,
            current_regime, regime_weights,
            global_bias, nifty_df
        )

        if sig is None:
            continue

        can, reason = risk.can_trade()
        if not can:
            break

        qty, t1, t2, t3, risk_amt = risk.size_position(
            sig.entry, sig.sl, sig.confidence)

        if qty <= 0:
            logger.debug(f"{sym}: qty=0, skipping")
            continue

        logger.info(
            f"SIGNAL: {sym} {sig.direction} {sig.strategy} "
            f"conf={sig.confidence*100:.0f}% | {sig.notes}"
        )
        alert_signal(
            sym, sig.direction, sig.strategy,
            sig.entry, sig.sl, t1, t2, t3,
            qty, risk_amt, sig.confidence, current_regime
        )

        healer.safe_call("Executor.Entry",
            executor.place_entry, sig, qty, t1, t2, t3)


# â”€â”€ EOD Swing Scanner â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def run_swing_scan():
    logger.info("EOD swing scan running...")
    try:
        nifty_df = fetch_daily_candles("Nifty 50", 60)
        swing_signals = []

        for sym in SWING_WATCHLIST:
            try:
                df = fetch_daily_candles(sym, 60)
                if df.empty:
                    continue
                sig = signals.scan_all(
                    sym, df, current_regime, regime_weights, "NEUTRAL", nifty_df)
                if sig and sig.confidence > 0.60:
                    swing_signals.append(sig)
            except Exception as e:
                logger.debug(f"Swing scan {sym}: {e}")

        swing_signals.sort(key=lambda s: s.confidence, reverse=True)
        alert_swing_setups(swing_signals)
        logger.info(f"Swing scan done: {len(swing_signals)} setups.")

    except Exception as e:
        log_error("run_swing_scan", e)
        alert_error("SwingScanner", str(e))


# â”€â”€ Daily P&L Summary â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def send_daily_summary():
    summary = risk.daily_summary()
    opt_report = ""

    if OPTIMIZER_ENABLED and optimizer.should_optimize():
        trade_history = risk.daily_trades
        new_weights = healer.safe_call(
            "Optimizer", optimizer.run_optimization, trade_history)
        if new_weights:
            global regime_weights
            regime_weights.update(new_weights)
        opt_report = optimizer.get_report()

    regime_summary = hmm.get_regime_summary()
    alert_daily_summary(summary, regime_summary["label"], opt_report)
    logger.info(f"Daily summary: {summary}")


# â”€â”€ Startup â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def startup():
    global current_regime, regime_weights

    mode = "ðŸŸ¢ LIVE" if LIVE_MODE else "ðŸ“„ PAPER"
    logger.info("=" * 60)
    logger.info(f"  QUANTUM ALPHA BOT Starting | {mode}")
    logger.info("=" * 60)

    # Register components with self-healer
    healer.register("DataFeed",       restart_fn=lambda: (feed.stop(), time.sleep(2), feed.start()))
    healer.register("HMM.Train",)
    healer.register("GlobalMarkets",  restart_fn=global_mkt.refresh)
    healer.register("Optimizer",)
    healer.start_monitor()

    # Reset daily state
    risk.reset_daily()

    # Global markets pre-market data
    logger.info("Fetching global markets...")
    healer.safe_call("GlobalMarkets", global_mkt._refresh_blocking)
    sentiment = global_mkt.get_sentiment()
    pre_market = global_mkt.get_pre_market_signal()

    logger.info(f"Global sentiment: {sentiment['display']}")
    logger.info(f"Expected gap: {pre_market['gap']}")

    # HMM regime detection
    logger.info("Running HMM regime detection...")
    update_regime()

    regime_summary = hmm.get_regime_summary()
    logger.info(f"Market regime: {regime_summary['label']}")

    # Seed candles
    logger.info("Seeding today's candles from Angel One...")
    healer.safe_call("DataFeed.Seed", feed.seed_from_rest)
    healer.safe_call("DataFeed.Start", feed.start)

    # Startup alert
    alert_startup(
        regime_label=regime_summary["label"],
        global_sentiment=sentiment["display"],
        gap=pre_market.get("gap", "Unknown"),
        mode=mode
    )

    logger.info(f"Strategy weights: {regime_weights}")
    logger.info("Waiting for market open (9:15 AM)...")


def shutdown():
    logger.info("Scheduled shutdown at 3:30 PM.")
    healer.safe_call("DataFeed.Stop", feed.stop)
    healer.stop()
    global RUNNING
    RUNNING = False


# â”€â”€ Main â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def main():
    startup()

    # HMM regime update every hour
    schedule.every(60).minutes.do(update_regime)
    # Main intraday loop every 5 seconds
    schedule.every(5).seconds.do(intraday_loop)
    # Global markets refresh every 15 min (handled inside loop too)
    schedule.every(15).minutes.do(global_mkt.refresh)
    # EOD events
    schedule.every().day.at("15:15").do(send_daily_summary)
    schedule.every().day.at("15:30").do(run_swing_scan)
    schedule.every().day.at("15:30").do(shutdown)

    logger.info("Scheduler running. Press Ctrl+C to stop.")
    try:
        while RUNNING:
            schedule.run_pending()
            time.sleep(1)
    except KeyboardInterrupt:
        logger.info("Stopped by user.")
        feed.stop()
        healer.stop()


if __name__ == "__main__":
    main()







