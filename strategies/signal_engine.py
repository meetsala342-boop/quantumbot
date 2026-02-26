"""
strategies/signal_engine.py — Multi-Strategy Signal Engine
============================================================
Strategies:
  1. ORB Breakout       — Opening Range Breakout with volume confirmation
  2. Momentum           — Multi-timeframe momentum with supertrend
  3. VWAP Reversal      — Price reverting to VWAP with RSI filter
  4. Quant Factor       — Multi-factor score (momentum + quality + value)
  5. Mean Reversion     — Bollinger Band / Z-score mean reversion

Each strategy returns a Signal with direction, entry, SL, confidence.
The SignalAggregator combines them with regime-weighted voting.
"""

import numpy as np
import pandas as pd
from dataclasses import dataclass, field
from typing import Optional
from core.logger import logger
from config import (
    RSI_PERIOD, MACD_FAST, MACD_SLOW, MACD_SIGNAL, ATR_PERIOD,
    BOLLINGER_PERIOD, BOLLINGER_STD, EMA_SHORT, EMA_MID, EMA_LONG,
    VOLUME_SMA, SUPERTREND_PERIOD, SUPERTREND_MULT,
    VWAP_CONFIRM, MOMENTUM_SCORE_DAYS, VOLUME_SURGE_THRESH,
    RISK_REWARD_T1, RISK_REWARD_T2, RISK_REWARD_T3
)


@dataclass
class Signal:
    symbol:     str
    direction:  str        # LONG | SHORT
    strategy:   str
    entry:      float
    sl:         float
    t1:         float
    t2:         float
    t3:         float
    confidence: float      # 0–1
    atr:        float = 0.0
    notes:      str   = ""
    indicators: dict  = field(default_factory=dict)


# ── Technical Indicator Library ───────────────────────────────────────────────

class Indicators:
    """Stateless indicator calculations on OHLCV DataFrames."""

    @staticmethod
    def rsi(close: pd.Series, period: int = 14) -> pd.Series:
        delta = close.diff()
        gain  = delta.clip(lower=0).rolling(period).mean()
        loss  = (-delta.clip(upper=0)).rolling(period).mean()
        rs    = gain / (loss + 1e-9)
        return 100 - 100 / (1 + rs)

    @staticmethod
    def macd(close: pd.Series, fast=12, slow=26, signal=9):
        ema_f  = close.ewm(span=fast).mean()
        ema_s  = close.ewm(span=slow).mean()
        line   = ema_f - ema_s
        sig    = line.ewm(span=signal).mean()
        hist   = line - sig
        return line, sig, hist

    @staticmethod
    def atr(high: pd.Series, low: pd.Series, close: pd.Series,
            period: int = 14) -> pd.Series:
        tr = pd.concat([
            high - low,
            (high - close.shift()).abs(),
            (low  - close.shift()).abs()
        ], axis=1).max(axis=1)
        return tr.rolling(period).mean()

    @staticmethod
    def vwap(high, low, close, volume) -> pd.Series:
        tp  = (high + low + close) / 3
        cv  = (tp * volume).cumsum()
        vs  = volume.cumsum()
        return cv / (vs + 1e-9)

    @staticmethod
    def supertrend(high, low, close, period=10, mult=3.0):
        atr_s  = Indicators.atr(high, low, close, period)
        hl2    = (high + low) / 2
        upper  = hl2 + mult * atr_s
        lower  = hl2 - mult * atr_s

        supertrend = pd.Series(np.nan, index=close.index)
        direction  = pd.Series(1, index=close.index)

        for i in range(1, len(close)):
            if close.iloc[i] > upper.iloc[i - 1]:
                direction.iloc[i] = 1
            elif close.iloc[i] < lower.iloc[i - 1]:
                direction.iloc[i] = -1
            else:
                direction.iloc[i] = direction.iloc[i - 1]
            supertrend.iloc[i] = lower.iloc[i] if direction.iloc[i] == 1 else upper.iloc[i]

        return supertrend, direction

    @staticmethod
    def bollinger(close, period=20, std=2.0):
        mid   = close.rolling(period).mean()
        sigma = close.rolling(period).std()
        upper = mid + std * sigma
        lower = mid - std * sigma
        return upper, mid, lower

    @staticmethod
    def ema(close, span):
        return close.ewm(span=span).mean()

    @staticmethod
    def orb(df: pd.DataFrame, start="09:15", end="09:30"):
        """Opening range high/low from 9:15–9:30 AM bars."""
        mask = (df.index.strftime("%H:%M") >= start) & \
               (df.index.strftime("%H:%M") <= end)
        orb_df = df[mask]
        if orb_df.empty:
            return None, None
        return float(orb_df["high"].max()), float(orb_df["low"].min())


# ── Individual Strategies ─────────────────────────────────────────────────────

class ORBStrategy:
    def __init__(self):
        self._orb_cache = {}   # symbol → {high, low, set_at}

    def update_orb(self, symbol: str, df: pd.DataFrame):
        high, low = Indicators.orb(df)
        if high and low:
            self._orb_cache[symbol] = {"high": high, "low": low}

    def scan(self, symbol: str, df: pd.DataFrame, regime: str = "SIDEWAYS") -> Optional[Signal]:
        """ORB breakout with volume + ATR confirmation."""
        if len(df) < 10:
            return None
        orb = self._orb_cache.get(symbol)
        if not orb:
            self.update_orb(symbol, df)
            orb = self._orb_cache.get(symbol)
        if not orb:
            return None

        close  = df["close"]
        high   = df["high"]
        low    = df["low"]
        volume = df["volume"]

        curr_close  = float(close.iloc[-1])
        orb_high    = orb["high"]
        orb_low     = orb["low"]

        # ATR for SL sizing
        atr_s  = Indicators.atr(high, low, close, ATR_PERIOD)
        curr_atr = float(atr_s.iloc[-1])
        if curr_atr == 0:
            return None

        # Volume confirmation
        vol_avg = float(volume.rolling(VOLUME_SMA).mean().iloc[-1])
        vol_surge = float(volume.iloc[-1]) > vol_avg * 1.3

        # VWAP filter
        vwap = Indicators.vwap(high, low, close, volume)
        curr_vwap = float(vwap.iloc[-1])

        # RSI filter
        rsi = Indicators.rsi(close)
        curr_rsi = float(rsi.iloc[-1])

        # ORB range — skip if too wide (choppy) or too narrow (false breakout risk)
        orb_range = orb_high - orb_low
        if orb_range < curr_atr * 0.5 or orb_range > curr_atr * 4:
            return None

        # LONG breakout
        if curr_close > orb_high and vol_surge:
            if VWAP_CONFIRM and curr_close < curr_vwap:
                return None
            if curr_rsi > 75:   # overbought
                return None

            sl   = orb_high - curr_atr * 1.0
            dist = curr_close - sl
            t1   = curr_close + dist * RISK_REWARD_T1
            t2   = curr_close + dist * RISK_REWARD_T2
            t3   = curr_close + dist * RISK_REWARD_T3

            conf = 0.60
            if vol_surge and curr_rsi > 55:
                conf += 0.10
            if regime == "BULL":
                conf += 0.10

            return Signal(
                symbol=symbol, direction="LONG", strategy="ORB_BREAKOUT",
                entry=curr_close, sl=sl, t1=t1, t2=t2, t3=t3,
                confidence=min(conf, 0.90), atr=curr_atr,
                notes=f"ORB High={orb_high:.2f} | ATR={curr_atr:.2f} | RSI={curr_rsi:.1f}",
                indicators={"rsi": curr_rsi, "vwap": curr_vwap, "orb_high": orb_high}
            )

        # SHORT breakdown
        if curr_close < orb_low and vol_surge:
            if VWAP_CONFIRM and curr_close > curr_vwap:
                return None
            if curr_rsi < 25:   # oversold
                return None

            sl   = orb_low + curr_atr * 1.0
            dist = sl - curr_close
            t1   = curr_close - dist * RISK_REWARD_T1
            t2   = curr_close - dist * RISK_REWARD_T2
            t3   = curr_close - dist * RISK_REWARD_T3

            conf = 0.60
            if vol_surge and curr_rsi < 45:
                conf += 0.10
            if regime == "BEAR":
                conf += 0.10

            return Signal(
                symbol=symbol, direction="SHORT", strategy="ORB_BREAKOUT",
                entry=curr_close, sl=sl, t1=t1, t2=t2, t3=t3,
                confidence=min(conf, 0.90), atr=curr_atr,
                notes=f"ORB Low={orb_low:.2f}",
                indicators={"rsi": curr_rsi, "vwap": curr_vwap, "orb_low": orb_low}
            )

        return None


class MomentumStrategy:
    def scan(self, symbol: str, df: pd.DataFrame, regime: str = "SIDEWAYS") -> Optional[Signal]:
        """
        Multi-timeframe momentum: EMA alignment + MACD crossover + Supertrend.
        """
        if len(df) < MACD_SLOW + MACD_SIGNAL + 10:
            return None

        close  = df["close"]
        high   = df["high"]
        low    = df["low"]
        volume = df["volume"]

        ema9   = Indicators.ema(close, EMA_SHORT)
        ema21  = Indicators.ema(close, EMA_MID)
        ema50  = Indicators.ema(close, EMA_LONG)
        rsi    = Indicators.rsi(close, RSI_PERIOD)
        macd_line, macd_sig, macd_hist = Indicators.macd(close, MACD_FAST, MACD_SLOW, MACD_SIGNAL)
        atr_s  = Indicators.atr(high, low, close, ATR_PERIOD)
        st, st_dir = Indicators.supertrend(high, low, close, SUPERTREND_PERIOD, SUPERTREND_MULT)
        vwap   = Indicators.vwap(high, low, close, volume)

        c   = float(close.iloc[-1])
        c1  = float(close.iloc[-2])
        e9  = float(ema9.iloc[-1])
        e21 = float(ema21.iloc[-1])
        e50 = float(ema50.iloc[-1])
        r   = float(rsi.iloc[-1])
        mh  = float(macd_hist.iloc[-1])
        mh1 = float(macd_hist.iloc[-2])
        sd  = float(st_dir.iloc[-1])
        atv = float(atr_s.iloc[-1])
        v   = float(vwap.iloc[-1])

        if atv == 0:
            return None

        vol_avg = float(volume.rolling(VOLUME_SMA).mean().iloc[-1])
        vol_ok  = float(volume.iloc[-1]) > vol_avg * VOLUME_SURGE_THRESH

        # LONG conditions: EMA alignment, MACD cross, Supertrend bullish
        long_score = 0
        if e9 > e21 > e50:                  long_score += 2
        elif e9 > e21:                       long_score += 1
        if mh > 0 and mh > mh1:             long_score += 2  # MACD hist rising
        if sd == 1:                          long_score += 2  # Supertrend bullish
        if 50 < r < 75:                      long_score += 1
        if c > v:                            long_score += 1  # above VWAP
        if vol_ok:                           long_score += 1
        if regime == "BULL":                 long_score += 1

        # SHORT conditions
        short_score = 0
        if e9 < e21 < e50:                  short_score += 2
        elif e9 < e21:                       short_score += 1
        if mh < 0 and mh < mh1:             short_score += 2
        if sd == -1:                         short_score += 2
        if 25 < r < 50:                      short_score += 1
        if c < v:                            short_score += 1
        if vol_ok:                           short_score += 1
        if regime == "BEAR":                 short_score += 1

        min_score = 6  # Need at least 6/10 points

        if long_score >= min_score and long_score > short_score:
            sl   = c - atv * 1.5
            dist = c - sl
            t1   = c + dist * RISK_REWARD_T1
            t2   = c + dist * RISK_REWARD_T2
            t3   = c + dist * RISK_REWARD_T3
            conf = min(0.50 + (long_score - min_score) * 0.05, 0.85)
            return Signal(
                symbol=symbol, direction="LONG", strategy="MOMENTUM",
                entry=c, sl=sl, t1=t1, t2=t2, t3=t3,
                confidence=conf, atr=atv,
                notes=f"Score={long_score}/10 | EMA {e9:.0f}>{e21:.0f}>{e50:.0f} | RSI={r:.0f}",
                indicators={"rsi": r, "macd_hist": mh, "supertrend_dir": sd, "score": long_score}
            )

        if short_score >= min_score and short_score > long_score:
            sl   = c + atv * 1.5
            dist = sl - c
            t1   = c - dist * RISK_REWARD_T1
            t2   = c - dist * RISK_REWARD_T2
            t3   = c - dist * RISK_REWARD_T3
            conf = min(0.50 + (short_score - min_score) * 0.05, 0.85)
            return Signal(
                symbol=symbol, direction="SHORT", strategy="MOMENTUM",
                entry=c, sl=sl, t1=t1, t2=t2, t3=t3,
                confidence=conf, atr=atv,
                notes=f"Score={short_score}/10 | RSI={r:.0f}",
                indicators={"rsi": r, "macd_hist": mh, "supertrend_dir": sd, "score": short_score}
            )

        return None


class VWAPReversalStrategy:
    """Price stretched away from VWAP — expects mean reversion to VWAP."""

    def scan(self, symbol: str, df: pd.DataFrame, regime: str = "SIDEWAYS") -> Optional[Signal]:
        if len(df) < 20:
            return None

        close  = df["close"]
        high   = df["high"]
        low    = df["low"]
        volume = df["volume"]

        vwap   = Indicators.vwap(high, low, close, volume)
        rsi    = Indicators.rsi(close)
        atr_s  = Indicators.atr(high, low, close, ATR_PERIOD)

        c   = float(close.iloc[-1])
        v   = float(vwap.iloc[-1])
        r   = float(rsi.iloc[-1])
        atv = float(atr_s.iloc[-1])

        if atv == 0 or v == 0:
            return None

        deviation = (c - v) / v    # % deviation from VWAP

        # LONG: price has fallen significantly below VWAP, RSI oversold
        if deviation < -0.015 and r < 35 and regime != "BEAR":
            sl   = c - atv * 1.2
            dist = c - sl
            t1   = c + dist * 1.2
            t2   = v                    # T2 = VWAP (target mean reversion)
            t3   = v + atv * 0.5
            conf = 0.55 + min(abs(deviation) * 10, 0.20)
            return Signal(
                symbol=symbol, direction="LONG", strategy="VWAP_REVERSAL",
                entry=c, sl=sl, t1=t1, t2=t2, t3=t3,
                confidence=min(conf, 0.80), atr=atv,
                notes=f"Below VWAP {deviation*100:.1f}% | RSI={r:.0f}",
                indicators={"rsi": r, "vwap": v, "deviation": deviation}
            )

        # SHORT: price has rallied significantly above VWAP, RSI overbought
        if deviation > 0.015 and r > 65 and regime != "BULL":
            sl   = c + atv * 1.2
            dist = sl - c
            t1   = c - dist * 1.2
            t2   = v
            t3   = v - atv * 0.5
            conf = 0.55 + min(deviation * 10, 0.20)
            return Signal(
                symbol=symbol, direction="SHORT", strategy="VWAP_REVERSAL",
                entry=c, sl=sl, t1=t1, t2=t2, t3=t3,
                confidence=min(conf, 0.80), atr=atv,
                notes=f"Above VWAP {deviation*100:.1f}% | RSI={r:.0f}",
                indicators={"rsi": r, "vwap": v, "deviation": deviation}
            )

        return None


class QuantFactorStrategy:
    """
    Multi-factor quant scoring: price momentum + volume + relative strength.
    Ranks stocks and trades top/bottom decile.
    """

    def compute_factor_score(self, symbol: str, df: pd.DataFrame,
                              nifty_df: Optional[pd.DataFrame] = None) -> float:
        """Score -1 to +1. Positive = bullish factor tilt."""
        if len(df) < max(MOMENTUM_SCORE_DAYS) + 5:
            return 0.0

        scores = []
        close  = df["close"]
        volume = df["volume"]

        # Multi-timeframe price momentum
        for days in MOMENTUM_SCORE_DAYS:
            if len(close) > days:
                ret = (float(close.iloc[-1]) / float(close.iloc[-days]) - 1)
                scores.append(np.clip(ret / 0.05, -1, 1))

        # Volume momentum (is volume increasing with price?)
        vol_avg  = float(volume.rolling(VOLUME_SMA).mean().iloc[-1])
        vol_curr = float(volume.iloc[-1])
        vol_score = np.clip((vol_curr / vol_avg - 1) / 1.0, -1, 1)
        scores.append(vol_score)

        # Relative strength vs Nifty
        if nifty_df is not None and not nifty_df.empty and len(nifty_df) > 20:
            stock_ret = float(close.iloc[-1]) / float(close.iloc[-20]) - 1
            nifty_ret = float(nifty_df["close"].iloc[-1]) / float(nifty_df["close"].iloc[-20]) - 1
            rs_score  = np.clip((stock_ret - nifty_ret) / 0.05, -1, 1)
            scores.append(rs_score * 1.5)  # Higher weight

        return float(np.mean(scores)) if scores else 0.0

    def scan(self, symbol: str, df: pd.DataFrame,
             nifty_df: Optional[pd.DataFrame] = None,
             regime: str = "SIDEWAYS") -> Optional[Signal]:

        score  = self.compute_factor_score(symbol, df, nifty_df)
        close  = df["close"]
        high   = df["high"]
        low    = df["low"]
        atr_s  = Indicators.atr(high, low, close, ATR_PERIOD)
        c      = float(close.iloc[-1])
        atv    = float(atr_s.iloc[-1])

        if atv == 0:
            return None

        if score > 0.40:   # Strong bullish factors
            sl   = c - atv * 1.5
            dist = c - sl
            t1   = c + dist * RISK_REWARD_T1
            t2   = c + dist * RISK_REWARD_T2
            t3   = c + dist * RISK_REWARD_T3
            conf = 0.50 + min(score * 0.3, 0.30)
            return Signal(
                symbol=symbol, direction="LONG", strategy="QUANT_FACTOR",
                entry=c, sl=sl, t1=t1, t2=t2, t3=t3,
                confidence=min(conf, 0.80), atr=atv,
                notes=f"Factor score={score:+.2f}",
                indicators={"factor_score": score}
            )

        if score < -0.40:  # Strong bearish factors
            sl   = c + atv * 1.5
            dist = sl - c
            t1   = c - dist * RISK_REWARD_T1
            t2   = c - dist * RISK_REWARD_T2
            t3   = c - dist * RISK_REWARD_T3
            conf = 0.50 + min(abs(score) * 0.3, 0.30)
            return Signal(
                symbol=symbol, direction="SHORT", strategy="QUANT_FACTOR",
                entry=c, sl=sl, t1=t1, t2=t2, t3=t3,
                confidence=min(conf, 0.80), atr=atv,
                notes=f"Factor score={score:+.2f}",
                indicators={"factor_score": score}
            )

        return None


class MeanReversionStrategy:
    """Bollinger Band squeeze + Z-score mean reversion."""

    def scan(self, symbol: str, df: pd.DataFrame, regime: str = "SIDEWAYS") -> Optional[Signal]:
        if len(df) < BOLLINGER_PERIOD + 5:
            return None

        # Works best in sideways regime
        if regime == "BULL" or regime == "BEAR":
            return None  # In trending markets, don't fight the trend

        close  = df["close"]
        high   = df["high"]
        low    = df["low"]
        upper, mid, lower = Indicators.bollinger(close, BOLLINGER_PERIOD, BOLLINGER_STD)
        atr_s  = Indicators.atr(high, low, close, ATR_PERIOD)
        rsi    = Indicators.rsi(close)

        c    = float(close.iloc[-1])
        c1   = float(close.iloc[-2])
        up   = float(upper.iloc[-1])
        lo   = float(lower.iloc[-1])
        mid_ = float(mid.iloc[-1])
        r    = float(rsi.iloc[-1])
        atv  = float(atr_s.iloc[-1])

        if atv == 0:
            return None

        # Z-score
        roll_std = float(close.rolling(BOLLINGER_PERIOD).std().iloc[-1])
        z_score  = (c - mid_) / (roll_std + 1e-9)

        # LONG: touched lower band, RSI oversold, starting to revert
        if c <= lo and c > c1 and r < 35 and z_score < -1.8:
            sl   = lo - atv * 0.5
            dist = mid_ - c    # target = middle band
            t1   = c + dist * 0.5
            t2   = mid_
            t3   = mid_ + atv * 0.5
            return Signal(
                symbol=symbol, direction="LONG", strategy="MEAN_REVERSION",
                entry=c, sl=sl, t1=t1, t2=t2, t3=t3,
                confidence=0.60, atr=atv,
                notes=f"BB Lower touch | Z={z_score:.2f} | RSI={r:.0f}",
                indicators={"z_score": z_score, "rsi": r, "bb_width": (up - lo) / mid_}
            )

        # SHORT: touched upper band, RSI overbought, starting to revert
        if c >= up and c < c1 and r > 65 and z_score > 1.8:
            sl   = up + atv * 0.5
            dist = c - mid_
            t1   = c - dist * 0.5
            t2   = mid_
            t3   = mid_ - atv * 0.5
            return Signal(
                symbol=symbol, direction="SHORT", strategy="MEAN_REVERSION",
                entry=c, sl=sl, t1=t1, t2=t2, t3=t3,
                confidence=0.60, atr=atv,
                notes=f"BB Upper touch | Z={z_score:.2f} | RSI={r:.0f}",
                indicators={"z_score": z_score, "rsi": r}
            )

        return None


# ── Signal Aggregator ─────────────────────────────────────────────────────────

class SignalAggregator:
    """
    Combines signals from all strategies using regime-weighted voting.
    Filters by global market bias, minimum confidence.
    """

    def __init__(self):
        self.orb          = ORBStrategy()
        self.momentum     = MomentumStrategy()
        self.vwap_rev     = VWAPReversalStrategy()
        self.quant_factor = QuantFactorStrategy()
        self.mean_rev     = MeanReversionStrategy()

    def scan_all(
        self,
        symbol: str,
        df: pd.DataFrame,
        regime: str = "SIDEWAYS",
        regime_weights: dict = None,
        global_bias: str = "NEUTRAL",
        nifty_df: Optional[pd.DataFrame] = None,
    ) -> Optional[Signal]:
        """
        Run all strategies, combine with weighted confidence.
        Returns best Signal or None.
        """
        if df.empty or len(df) < 30:
            return None

        weights = regime_weights or {
            "ORB_BREAKOUT":   0.25,
            "MOMENTUM":       0.25,
            "VWAP_REVERSAL":  0.20,
            "QUANT_FACTOR":   0.20,
            "MEAN_REVERSION": 0.10,
        }

        signals = {}

        # Run strategies
        try:
            s = self.orb.scan(symbol, df, regime)
            if s:
                signals["ORB_BREAKOUT"] = s
        except Exception as e:
            logger.debug(f"ORB error {symbol}: {e}")

        try:
            s = self.momentum.scan(symbol, df, regime)
            if s:
                signals["MOMENTUM"] = s
        except Exception as e:
            logger.debug(f"Momentum error {symbol}: {e}")

        try:
            s = self.vwap_rev.scan(symbol, df, regime)
            if s:
                signals["VWAP_REVERSAL"] = s
        except Exception as e:
            logger.debug(f"VWAP error {symbol}: {e}")

        try:
            s = self.quant_factor.scan(symbol, df, nifty_df, regime)
            if s:
                signals["QUANT_FACTOR"] = s
        except Exception as e:
            logger.debug(f"Quant error {symbol}: {e}")

        try:
            s = self.mean_rev.scan(symbol, df, regime)
            if s:
                signals["MEAN_REVERSION"] = s
        except Exception as e:
            logger.debug(f"MeanRev error {symbol}: {e}")

        if not signals:
            return None

        # Vote — weighted by strategy weight and individual confidence
        long_score  = 0.0
        short_score = 0.0
        long_signals  = []
        short_signals = []

        for name, sig in signals.items():
            w = weights.get(name, 0.2)
            weighted_conf = sig.confidence * w
            if sig.direction == "LONG":
                long_score += weighted_conf
                long_signals.append(sig)
            else:
                short_score += weighted_conf
                short_signals.append(sig)

        # Global bias adjustment
        if global_bias == "LONG_BIAS":
            long_score  *= 1.15
        elif global_bias == "SHORT_BIAS":
            short_score *= 1.15

        # Need meaningful edge
        min_threshold = 0.12

        if long_score > short_score and long_score > min_threshold:
            # Aggregate: use highest confidence long signal as base
            best = max(long_signals, key=lambda s: s.confidence)
            # Boost confidence by number of confirming strategies
            boost = len(long_signals) * 0.03
            best.confidence = min(best.confidence + boost, 0.92)
            best.notes     += f" | {len(long_signals)} strategy confirm"
            return best

        if short_score > long_score and short_score > min_threshold:
            best = max(short_signals, key=lambda s: s.confidence)
            boost = len(short_signals) * 0.03
            best.confidence = min(best.confidence + boost, 0.92)
            best.notes     += f" | {len(short_signals)} strategy confirm"
            return best

        return None

    def update_orb(self, symbol: str, df: pd.DataFrame):
        self.orb.update_orb(symbol, df)
