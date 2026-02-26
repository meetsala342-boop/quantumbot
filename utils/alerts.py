"""
utils/alerts.py — Telegram Alert System
"""
import requests
from datetime import datetime
from core.logger import logger
from config import TELEGRAM_TOKEN, TELEGRAM_CHAT_ID, LIVE_MODE


def _send(msg: str):
    if not TELEGRAM_TOKEN or TELEGRAM_TOKEN == "YOUR_BOT_TOKEN":
        logger.info(f"[ALERT] {msg}")
        return
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    try:
        requests.post(url, json={"chat_id": TELEGRAM_CHAT_ID, "text": msg,
                                  "parse_mode": "HTML"}, timeout=5)
    except Exception as e:
        logger.warning(f"Telegram send failed: {e}")


def alert_startup(regime_label: str, global_sentiment: str, gap: str, mode: str):
    emoji = "🟢" if "LIVE" in mode else "📄"
    msg = (
        f"{emoji} <b>Quantum Alpha Bot Started</b>\n"
        f"Mode: {mode}\n"
        f"Regime: {regime_label}\n"
        f"Global: {global_sentiment}\n"
        f"Gap: {gap}\n"
        f"Time: {datetime.now().strftime('%H:%M:%S')}"
    )
    _send(msg)


def alert_regime_change(old: str, new: str, confidence: float):
    _send(
        f"🔄 <b>Regime Change</b>\n"
        f"{old} → {new} (conf {confidence*100:.0f}%)\n"
        f"Strategy weights auto-adjusted."
    )


def alert_signal(sym, direction, strategy, entry, sl, t1, t2, t3, qty, risk, confidence, regime):
    arrow = "🟢 LONG" if direction == "LONG" else "🔴 SHORT"
    _send(
        f"{arrow} <b>{sym}</b> | {strategy}\n"
        f"Entry: {entry:.2f} | SL: {sl:.2f}\n"
        f"T1: {t1:.2f} | T2: {t2:.2f} | T3: {t3:.2f}\n"
        f"Qty: {qty} | Risk: ₹{risk:.0f}\n"
        f"Confidence: {confidence*100:.0f}% | Regime: {regime}"
    )


def alert_exit(sym, exit_price, reason, pnl, portion):
    icon = "✅" if pnl > 0 else "❌"
    _send(
        f"{icon} <b>{sym} EXIT {portion}</b>\n"
        f"Price: {exit_price:.2f} | PnL: ₹{pnl:+.0f}\n"
        f"Reason: {reason}"
    )


def alert_orb_levels(sym, high, low):
    _send(f"📏 <b>ORB {sym}</b>\nHigh: {high:.2f} | Low: {low:.2f}")


def alert_daily_summary(summary: dict, regime: str, optimizer_report: str = ""):
    wr = summary["win_rate"]
    pnl = summary["total_pnl"]
    icon = "🟢" if pnl > 0 else "🔴"
    msg = (
        f"{icon} <b>Daily Summary</b>\n"
        f"P&L: ₹{pnl:+,.0f} ({summary['pct_return']:+.2f}%)\n"
        f"Trades: {summary['total_trades']} | "
        f"W/L: {summary['winners']}/{summary['losers']} | WR: {wr:.0f}%\n"
        f"Regime: {regime}"
    )
    if optimizer_report:
        msg += f"\n\n{optimizer_report[:500]}"
    _send(msg)


def alert_daily_loss_hit(loss: float, cap: float):
    _send(
        f"🚨 <b>DAILY LOSS LIMIT HIT</b>\n"
        f"Loss: ₹{loss:,.0f} / Cap: ₹{cap:,.0f}\n"
        f"All trading STOPPED for today."
    )


def alert_error(component: str, error: str):
    _send(f"⚠️ <b>Error: {component}</b>\n{error[:300]}")


def alert_health(summary: str):
    _send(f"🏥 <b>Health Check</b>\n{summary}")


def alert_global_markets(snapshot: list, sentiment: dict):
    lines = [f"🌍 <b>Global Markets</b> | {sentiment['display']}"]
    for m in snapshot[:6]:
        lines.append(f"  {m['name']}: {m['last']} {m['change']}")
    _send("\n".join(lines))


def alert_swing_setups(signals: list):
    if not signals:
        _send("📊 EOD Swing Scan: No setups found today.")
        return
    lines = ["📊 <b>EOD Swing Setups</b>"]
    for s in signals[:5]:
        lines.append(
            f"  {'🟢' if s.direction=='LONG' else '🔴'} {s.symbol} "
            f"| {s.strategy} | conf {s.confidence*100:.0f}%"
        )
    _send("\n".join(lines))
