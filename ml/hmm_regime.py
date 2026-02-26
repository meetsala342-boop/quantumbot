"""
ml/hmm_regime.py — Gaussian HMM Market Regime Detection
=========================================================
Uses hmmlearn's GaussianHMM to classify market into:
  State 0: BEAR  (negative returns, high volatility)
  State 1: SIDEWAYS (low returns, low volatility)
  State 2: BULL  (positive returns, rising momentum)

Features used:
  - Log returns
  - Volatility (rolling std)
  - Volume ratio
  - RSI normalised
  - MACD signal

The model auto-labels states by mean return (lowest=Bear, highest=Bull).
Retrains every 24 hours on fresh data.
"""

import numpy as np
import pandas as pd
import pickle
import threading
from datetime import datetime, timedelta
from pathlib import Path

try:
    from hmmlearn.hmm import GaussianHMM
    HMM_AVAILABLE = True
except ImportError:
    HMM_AVAILABLE = False

from core.logger import logger, log_error
from config import HMM_STATES, HMM_LOOKBACK_DAYS, HMM_RETRAIN_HOURS

MODEL_PATH = Path("logs/hmm_model.pkl")

# Regime labels (mapped after sorting by mean return)
REGIME_NAMES = {0: "BEAR", 1: "SIDEWAYS", 2: "BULL"}
REGIME_COLORS = {"BEAR": "🔴", "SIDEWAYS": "🟡", "BULL": "🟢"}


class GaussianHMMRegime:
    """
    Gaussian HMM-based market regime classifier.
    Trained on Nifty 50 daily OHLCV data.

    Usage:
        hmm = GaussianHMMRegime()
        hmm.fit(nifty_df)
        regime, confidence = hmm.predict_current(nifty_df)
        weights = hmm.get_strategy_weights(regime)
    """

    def __init__(self):
        self.model          = None
        self.state_map      = {}        # HMM state → BEAR/SIDEWAYS/BULL
        self.last_trained   = None
        self.current_regime = "SIDEWAYS"
        self.confidence     = 0.5
        self._lock          = threading.Lock()
        self._load_model()

    # ── Feature Engineering ───────────────────────────────────────────────────

    def _build_features(self, df: pd.DataFrame) -> np.ndarray:
        """Convert OHLCV DataFrame into HMM feature matrix."""
        d = df.copy()

        # Log returns
        d["log_ret"] = np.log(d["close"] / d["close"].shift(1))

        # Realised volatility (5-day rolling std of log returns)
        d["vol_5"]   = d["log_ret"].rolling(5).std()

        # Volume ratio vs 20-day average
        d["vol_ratio"] = d["volume"] / d["volume"].rolling(20).mean()

        # RSI (14)
        delta   = d["close"].diff()
        gain    = delta.clip(lower=0).rolling(14).mean()
        loss    = (-delta.clip(upper=0)).rolling(14).mean()
        rs      = gain / (loss + 1e-9)
        d["rsi_norm"] = (100 - 100 / (1 + rs)) / 100   # 0–1

        # MACD signal line (normalised by price)
        ema12         = d["close"].ewm(span=12).mean()
        ema26         = d["close"].ewm(span=26).mean()
        d["macd_norm"] = (ema12 - ema26) / d["close"]

        # Momentum (10-day)
        d["mom_10"] = d["close"].pct_change(10)

        d.dropna(inplace=True)

        features = d[["log_ret", "vol_5", "vol_ratio",
                       "rsi_norm", "macd_norm", "mom_10"]].values
        return features, d.index

    # ── Model training ─────────────────────────────────────────────────────────

    def fit(self, df: pd.DataFrame) -> bool:
        """Train Gaussian HMM on daily OHLCV data."""
        if not HMM_AVAILABLE:
            logger.warning("hmmlearn not installed — using rule-based fallback.")
            return False

        with self._lock:
            try:
                features, _ = self._build_features(df)
                if len(features) < 50:
                    logger.warning("Not enough data to train HMM.")
                    return False

                model = GaussianHMM(
                    n_components = HMM_STATES,
                    covariance_type = "full",
                    n_iter = 200,
                    tol    = 1e-4,
                    random_state = 42,
                )
                model.fit(features)
                self.model = model

                # Map states: sort by mean log return (lowest=Bear, highest=Bull)
                mean_rets = model.means_[:, 0]          # log_ret is feature 0
                rank      = np.argsort(mean_rets)        # ascending
                self.state_map = {}
                labels = ["BEAR", "SIDEWAYS", "BULL"]
                for i, hmm_state in enumerate(rank):
                    self.state_map[hmm_state] = labels[i]

                self.last_trained = datetime.now()
                self._save_model()

                logger.info(
                    f"HMM trained on {len(features)} samples | "
                    f"States: {self.state_map}"
                )
                return True

            except Exception as e:
                log_error("HMM.fit", e)
                return False

    def predict_current(self, df: pd.DataFrame):
        """
        Predict current market regime from recent data.
        Returns (regime_name, confidence_0_to_1)
        """
        # Fallback if HMM not available or not trained
        if not HMM_AVAILABLE or self.model is None:
            return self._rule_based_regime(df)

        with self._lock:
            try:
                features, _ = self._build_features(df)
                if len(features) < 5:
                    return self.current_regime, self.confidence

                # Use last N bars
                recent = features[-min(30, len(features)):]
                lengths = [len(recent)]

                hidden_states = self.model.predict(recent)
                probs         = self.model.predict_proba(recent)

                # Current regime = last bar's state
                last_state    = hidden_states[-1]
                last_probs    = probs[-1]
                regime        = self.state_map.get(last_state, "SIDEWAYS")
                confidence    = float(last_probs[last_state])

                # Smooth: majority vote over last 5 bars
                recent_regimes = [self.state_map.get(s, "SIDEWAYS") for s in hidden_states[-5:]]
                from collections import Counter
                majority = Counter(recent_regimes).most_common(1)[0][0]

                self.current_regime = majority
                self.confidence     = confidence

                return majority, confidence

            except Exception as e:
                log_error("HMM.predict", e)
                return self._rule_based_regime(df)

    def should_retrain(self) -> bool:
        if self.last_trained is None:
            return True
        hours_since = (datetime.now() - self.last_trained).total_seconds() / 3600
        return hours_since >= HMM_RETRAIN_HOURS

    # ── Rule-based fallback ───────────────────────────────────────────────────

    def _rule_based_regime(self, df: pd.DataFrame):
        """Simple rule-based regime when HMM not available."""
        if df.empty or len(df) < 20:
            return "SIDEWAYS", 0.5

        close = df["close"]
        ema20 = close.ewm(span=20).mean()
        ema50 = close.ewm(span=50).mean()

        # RSI
        delta = close.diff()
        gain  = delta.clip(lower=0).rolling(14).mean()
        loss  = (-delta.clip(upper=0)).rolling(14).mean()
        rsi   = 100 - 100 / (1 + gain / (loss + 1e-9))
        curr_rsi = float(rsi.iloc[-1])

        curr_close = float(close.iloc[-1])
        curr_ema20 = float(ema20.iloc[-1])
        curr_ema50 = float(ema50.iloc[-1])

        # 20-day return
        ret_20 = (curr_close / float(close.iloc[-20]) - 1) if len(close) >= 20 else 0

        if curr_close > curr_ema20 > curr_ema50 and curr_rsi > 55 and ret_20 > 0.03:
            return "BULL", 0.75
        elif curr_close < curr_ema20 < curr_ema50 and curr_rsi < 45 and ret_20 < -0.03:
            return "BEAR", 0.75
        else:
            return "SIDEWAYS", 0.6

    # ── Strategy weights by regime ────────────────────────────────────────────

    def get_strategy_weights(self, regime: str) -> dict:
        """
        Return dynamically adjusted strategy weights based on current regime.
        In Bull: favour momentum/ORB breakouts.
        In Bear: favour short momentum, mean reversion is dangerous.
        In Sideways: favour VWAP reversals, mean reversion.
        """
        weights = {
            "BULL": {
                "ORB_BREAKOUT":   0.30,
                "MOMENTUM":       0.35,
                "VWAP_REVERSAL":  0.15,
                "QUANT_FACTOR":   0.15,
                "MEAN_REVERSION": 0.05,
            },
            "BEAR": {
                "ORB_BREAKOUT":   0.20,
                "MOMENTUM":       0.30,   # short-side momentum
                "VWAP_REVERSAL":  0.20,
                "QUANT_FACTOR":   0.20,
                "MEAN_REVERSION": 0.10,
            },
            "SIDEWAYS": {
                "ORB_BREAKOUT":   0.15,
                "MOMENTUM":       0.15,
                "VWAP_REVERSAL":  0.30,
                "QUANT_FACTOR":   0.20,
                "MEAN_REVERSION": 0.20,
            },
        }
        return weights.get(regime, weights["SIDEWAYS"])

    # ── Regime summary ────────────────────────────────────────────────────────

    def get_regime_summary(self) -> dict:
        emoji = REGIME_COLORS.get(self.current_regime, "⚪")
        return {
            "regime":     self.current_regime,
            "confidence": round(self.confidence * 100, 1),
            "emoji":      emoji,
            "label":      f"{emoji} {self.current_regime} ({self.confidence*100:.0f}% conf)",
            "trained_at": self.last_trained.strftime("%H:%M") if self.last_trained else "Never",
        }

    # ── Persistence ───────────────────────────────────────────────────────────

    def _save_model(self):
        try:
            with open(MODEL_PATH, "wb") as f:
                pickle.dump({
                    "model":      self.model,
                    "state_map":  self.state_map,
                    "trained_at": self.last_trained,
                }, f)
        except Exception as e:
            log_error("HMM.save", e)

    def _load_model(self):
        try:
            if MODEL_PATH.exists():
                with open(MODEL_PATH, "rb") as f:
                    data = pickle.load(f)
                self.model       = data["model"]
                self.state_map   = data["state_map"]
                self.last_trained = data["trained_at"]
                logger.info(f"HMM model loaded (trained {self.last_trained})")
        except Exception as e:
            log_error("HMM.load", e)
