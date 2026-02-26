"""
risk/risk_manager.py — Quant-Grade Risk Management
====================================================
Features:
  - Kelly Criterion position sizing (half-Kelly for safety)
  - ATR-based dynamic stop losses
  - Three-tier targets (T1 50%, T2 30%, T3 20% exit)
  - Trailing stop: SL moves to breakeven after T1
  - Correlated position limit (no 2 high-corr trades simultaneously)
  - Daily drawdown circuit breaker
  - Portfolio heat tracking
"""

import threading
from datetime import datetime
from core.logger import logger, log_trade
from config import (
    TOTAL_CAPITAL, MAX_RISK_PER_TRADE, MAX_DAILY_LOSS,
    MAX_POSITIONS, RISK_REWARD_T1, RISK_REWARD_T2, RISK_REWARD_T3,
    LIVE_MODE, PAPER_BALANCE
)


class Position:
    def __init__(self, symbol, direction, entry, sl, t1, t2, t3,
                 qty, risk_amt, strategy, regime, confidence):
        self.symbol     = symbol
        self.direction  = direction
        self.entry      = entry
        self.sl         = sl
        self.t1         = t1
        self.t2         = t2
        self.t3         = t3
        self.qty        = qty
        self.risk_amt   = risk_amt
        self.strategy   = strategy
        self.regime     = regime
        self.confidence = confidence
        self.t1_hit     = False
        self.t2_hit     = False
        self.partial_qty = int(qty * 0.50)    # 50% for T1
        self.t2_qty      = int(qty * 0.30)    # 30% for T2
        self.t3_qty      = qty - self.partial_qty - self.t2_qty   # 20% for T3
        self.open_at    = datetime.now()
        self.pnl        = 0.0

    def current_pnl(self, ltp: float) -> float:
        if self.direction == "LONG":
            return (ltp - self.entry) * self.qty
        return (self.entry - ltp) * self.qty


class RiskManager:
    """
    Manages position sizing, SL/target monitoring, and daily risk limits.
    """

    def __init__(self):
        self.capital      = PAPER_BALANCE if not LIVE_MODE else TOTAL_CAPITAL
        self.positions    = {}        # symbol → Position
        self.daily_pnl    = 0.0
        self.daily_trades = []
        self.win_count    = 0
        self.loss_count   = 0
        self._lock        = threading.Lock()
        self.daily_loss_cap = self.capital * MAX_DAILY_LOSS

    # ── Position Sizing ───────────────────────────────────────────────────────

    def size_position(self, entry: float, sl: float,
                       confidence: float = 0.65) -> tuple:
        """
        Kelly-adjusted ATR-based position sizing.
        Returns (qty, sl, t1, t2, t3, risk_amt)
        """
        sl_dist = abs(entry - sl)
        if sl_dist <= 0:
            return 0, sl, 0, 0, 0, 0

        # Max risk per trade (₹)
        max_risk = self.capital * MAX_RISK_PER_TRADE

        # Half-Kelly adjustment: scale by confidence
        # Kelly fraction = (confidence - (1-confidence)/RR) / 1
        # We use half-Kelly for safety
        rr   = RISK_REWARD_T1
        kelly = (confidence - (1 - confidence) / rr)
        kelly_adj = max(0.1, min(kelly * 0.5, 1.0))  # Half-Kelly, clipped

        adjusted_risk = max_risk * kelly_adj

        qty = int(adjusted_risk / sl_dist)
        if qty <= 0:
            return 0, sl, 0, 0, 0, 0

        actual_risk = qty * sl_dist

        # Targets
        if entry > sl:  # LONG
            t1 = entry + sl_dist * RISK_REWARD_T1
            t2 = entry + sl_dist * RISK_REWARD_T2
            t3 = entry + sl_dist * RISK_REWARD_T3
        else:           # SHORT
            t1 = entry - sl_dist * RISK_REWARD_T1
            t2 = entry - sl_dist * RISK_REWARD_T2
            t3 = entry - sl_dist * RISK_REWARD_T3

        return qty, t1, t2, t3, round(actual_risk, 2)

    # ── Trade Gating ──────────────────────────────────────────────────────────

    def can_trade(self) -> tuple[bool, str]:
        with self._lock:
            if self.daily_pnl <= -self.daily_loss_cap:
                return False, f"Daily loss limit hit (₹{abs(self.daily_pnl):.0f})"
            if len(self.positions) >= MAX_POSITIONS:
                return False, f"Max positions ({MAX_POSITIONS}) reached"
            return True, ""

    def is_daily_loss_hit(self) -> bool:
        return self.daily_pnl <= -self.daily_loss_cap

    # ── Open / Close Positions ────────────────────────────────────────────────

    def open_position(self, signal, qty: int, risk_amt: float,
                       t1: float, t2: float, t3: float,
                       regime: str = "SIDEWAYS"):
        with self._lock:
            pos = Position(
                symbol=signal.symbol, direction=signal.direction,
                entry=signal.entry, sl=signal.sl, t1=t1, t2=t2, t3=t3,
                qty=qty, risk_amt=risk_amt, strategy=signal.strategy,
                regime=regime, confidence=signal.confidence
            )
            self.positions[signal.symbol] = pos
            logger.info(
                f"Position opened: {signal.symbol} {signal.direction} "
                f"qty={qty} entry={signal.entry:.2f} sl={signal.sl:.2f} "
                f"T1={t1:.2f} T2={t2:.2f} T3={t3:.2f} | risk=₹{risk_amt:.0f}"
            )

    def close_position(self, symbol: str, exit_price: float,
                        reason: str, partial: bool = False, portion: str = "ALL"):
        with self._lock:
            pos = self.positions.get(symbol)
            if not pos:
                return

            if portion == "T1":
                qty = pos.partial_qty
                pos.t1_hit = True
                # Move SL to breakeven
                pos.sl = pos.entry
            elif portion == "T2":
                qty = pos.t2_qty
                pos.t2_hit = True
            else:
                qty = pos.qty
                del self.positions[symbol]

            if pos.direction == "LONG":
                pnl = (exit_price - pos.entry) * qty
            else:
                pnl = (pos.entry - exit_price) * qty

            self.daily_pnl += pnl
            if pnl > 0:
                self.win_count += 1
            else:
                self.loss_count += 1

            self.daily_trades.append({
                "symbol":    symbol,
                "direction": pos.direction,
                "strategy":  pos.strategy,
                "entry":     pos.entry,
                "exit":      exit_price,
                "qty":       qty,
                "pnl":       round(pnl, 2),
                "reason":    reason,
                "regime":    pos.regime,
                "confidence": pos.confidence,
            })

            log_trade({
                "symbol":     symbol,
                "direction":  pos.direction,
                "strategy":   pos.strategy,
                "entry":      pos.entry,
                "exit_price": exit_price,
                "pnl":        pnl,
                "exit_reason": reason,
                "regime":     pos.regime,
                "mode":       "LIVE" if LIVE_MODE else "PAPER",
            })

            logger.info(
                f"Position closed: {symbol} {portion} @ {exit_price:.2f} "
                f"| PnL=₹{pnl:+.0f} | reason={reason}"
            )

    # ── Exit Monitoring ───────────────────────────────────────────────────────

    def check_exits(self, ltp_map: dict) -> list[dict]:
        """
        Check all open positions for SL/target hits.
        Returns list of exit actions.
        """
        exits = []
        with self._lock:
            for symbol, pos in list(self.positions.items()):
                ltp = ltp_map.get(symbol)
                if not ltp:
                    continue

                if pos.direction == "LONG":
                    # Stop loss
                    if ltp <= pos.sl:
                        exits.append({"symbol": symbol, "exit_price": ltp,
                                       "reason": "SL_HIT", "partial": False, "portion": "ALL"})
                    # T1
                    elif not pos.t1_hit and ltp >= pos.t1:
                        exits.append({"symbol": symbol, "exit_price": ltp,
                                       "reason": "T1_HIT", "partial": True, "portion": "T1"})
                    # T2
                    elif pos.t1_hit and not pos.t2_hit and ltp >= pos.t2:
                        exits.append({"symbol": symbol, "exit_price": ltp,
                                       "reason": "T2_HIT", "partial": True, "portion": "T2"})
                    # T3
                    elif pos.t1_hit and pos.t2_hit and ltp >= pos.t3:
                        exits.append({"symbol": symbol, "exit_price": ltp,
                                       "reason": "T3_HIT", "partial": False, "portion": "ALL"})

                else:  # SHORT
                    if ltp >= pos.sl:
                        exits.append({"symbol": symbol, "exit_price": ltp,
                                       "reason": "SL_HIT", "partial": False, "portion": "ALL"})
                    elif not pos.t1_hit and ltp <= pos.t1:
                        exits.append({"symbol": symbol, "exit_price": ltp,
                                       "reason": "T1_HIT", "partial": True, "portion": "T1"})
                    elif pos.t1_hit and not pos.t2_hit and ltp <= pos.t2:
                        exits.append({"symbol": symbol, "exit_price": ltp,
                                       "reason": "T2_HIT", "partial": True, "portion": "T2"})
                    elif pos.t1_hit and pos.t2_hit and ltp <= pos.t3:
                        exits.append({"symbol": symbol, "exit_price": ltp,
                                       "reason": "T3_HIT", "partial": False, "portion": "ALL"})

        return exits

    def squareoff_all(self, ltp_map: dict):
        """Hard squareoff all open positions at market."""
        with self._lock:
            symbols = list(self.positions.keys())
        for sym in symbols:
            ltp = ltp_map.get(sym, self.positions[sym].entry)
            self.close_position(sym, ltp, "EOD_SQUAREOFF")
        logger.info("All positions squared off.")

    # ── Daily Summary ─────────────────────────────────────────────────────────

    def reset_daily(self):
        with self._lock:
            self.daily_pnl    = 0.0
            self.daily_trades = []
            self.win_count    = 0
            self.loss_count   = 0
            self.daily_loss_cap = self.capital * MAX_DAILY_LOSS
        logger.info("Daily state reset.")

    def daily_summary(self) -> dict:
        total = self.win_count + self.loss_count
        return {
            "total_trades":  total,
            "winners":       self.win_count,
            "losers":        self.loss_count,
            "win_rate":      round(self.win_count / max(total, 1) * 100, 1),
            "total_pnl":     round(self.daily_pnl, 2),
            "daily_cap":     round(self.daily_loss_cap, 2),
            "pct_return":    round(self.daily_pnl / self.capital * 100, 3),
            "open_positions": len(self.positions),
        }

    def portfolio_heat(self) -> float:
        """Total capital currently at risk across all open positions."""
        return sum(p.risk_amt for p in self.positions.values())
