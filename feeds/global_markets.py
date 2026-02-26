"""
feeds/global_markets.py — Global Market Sentiment & Correlation Engine
=======================================================================
Fetches US futures, VIX, Gold, Crude, Dollar Index, Asian indices.
Computes:
  - Pre-market sentiment score (-1 to +1)
  - Correlation with Nifty (30-day rolling)
  - Regime-adjusted global signal
  - Pattern recognition: Gap-up/Gap-down conditions

Data source: yfinance (free, no API key needed)
"""

import numpy as np
import pandas as pd
import threading
import time
from datetime import datetime, timedelta

try:
    import yfinance as yf
    YF_AVAILABLE = True
except ImportError:
    YF_AVAILABLE = False

from core.logger import logger, log_error
from config import GLOBAL_INDICES, GLOBAL_CORRELATION_WINDOW, GLOBAL_SENTIMENT_WEIGHT


class GlobalMarketAnalyzer:
    """
    Analyses global markets to bias NSE intraday signals.

    Usage:
        gm = GlobalMarketAnalyzer()
        gm.refresh()
        sentiment = gm.get_sentiment()
        corr = gm.get_nifty_correlations()
        signal = gm.get_trade_bias()
    """

    REFRESH_MINUTES = 15   # Refresh global data every 15 minutes

    def __init__(self):
        self._data          = {}        # ticker → latest price data
        self._daily         = {}        # ticker → daily OHLCV DataFrame
        self._last_refresh  = None
        self._lock          = threading.Lock()
        self.sentiment_score = 0.0      # -1 (very bearish) to +1 (very bullish)
        self.correlations    = {}       # ticker → correlation with Nifty

    # ── Data Fetch ────────────────────────────────────────────────────────────

    def refresh(self):
        """Fetch latest global market data. Non-blocking (runs in background thread)."""
        t = threading.Thread(target=self._refresh_blocking, daemon=True)
        t.start()

    def _refresh_blocking(self):
        if not YF_AVAILABLE:
            logger.warning("yfinance not installed — global market feed disabled.")
            return

        with self._lock:
            try:
                tickers = list(GLOBAL_INDICES.values())
                data = yf.download(
                    tickers,
                    period="2d",
                    interval="5m",
                    group_by="ticker",
                    progress=False,
                    threads=True,
                )
                self._parse_intraday(data, tickers)

                # Daily for correlation
                daily = yf.download(
                    tickers,
                    period=f"{GLOBAL_CORRELATION_WINDOW + 5}d",
                    interval="1d",
                    group_by="ticker",
                    progress=False,
                    threads=True,
                )
                self._parse_daily(daily, tickers)

                self._compute_sentiment()
                self._compute_correlations()
                self._last_refresh = datetime.now()
                logger.info(f"Global markets refreshed | Sentiment: {self.sentiment_score:+.2f}")

            except Exception as e:
                log_error("GlobalMarkets.refresh", e)

    def _parse_intraday(self, data, tickers):
        for ticker in tickers:
            try:
                if len(tickers) == 1:
                    df = data
                else:
                    df = data[ticker] if ticker in data.columns.get_level_values(0) else pd.DataFrame()
                if df is None or df.empty:
                    continue
                df.dropna(inplace=True)
                if not df.empty:
                    self._data[ticker] = {
                        "last":    float(df["Close"].iloc[-1]),
                        "prev":    float(df["Close"].iloc[0]),
                        "high":    float(df["High"].max()),
                        "low":     float(df["Low"].min()),
                        "change":  float(df["Close"].pct_change().iloc[-1]),
                        "df":      df,
                    }
            except Exception:
                pass

    def _parse_daily(self, data, tickers):
        for ticker in tickers:
            try:
                if len(tickers) == 1:
                    df = data
                else:
                    df = data[ticker] if ticker in data.columns.get_level_values(0) else pd.DataFrame()
                if df is not None and not df.empty:
                    self._daily[ticker] = df.dropna()
            except Exception:
                pass

    # ── Sentiment Scoring ─────────────────────────────────────────────────────

    def _compute_sentiment(self):
        """
        Score = weighted average of key global indicator changes.
        Positive = bullish for NSE, Negative = bearish.
        """
        scores = {}

        # S&P 500 futures — most influential
        sp_ticker = GLOBAL_INDICES.get("US_FUTURES", "ES=F")
        if sp_ticker in self._data:
            chg = self._data[sp_ticker]["change"]
            scores["sp500"] = np.clip(chg / 0.02, -1, 1) * 0.35  # 35% weight

        # VIX — inverse (high VIX = fear = bearish for NSE)
        vix_ticker = GLOBAL_INDICES.get("VIX", "^VIX")
        if vix_ticker in self._data:
            vix_chg = self._data[vix_ticker]["change"]
            scores["vix"] = np.clip(-vix_chg / 0.10, -1, 1) * 0.20  # 20% weight

        # Gold — complex: mild hedge, slight positive correlation in extreme fear
        gold_ticker = GLOBAL_INDICES.get("GOLD", "GC=F")
        if gold_ticker in self._data:
            gold_chg = self._data[gold_ticker]["change"]
            scores["gold"] = np.clip(gold_chg / 0.02, -1, 1) * 0.10

        # Crude — positive for energy, mixed overall; weak signal
        crude_ticker = GLOBAL_INDICES.get("CRUDE", "CL=F")
        if crude_ticker in self._data:
            crude_chg = self._data[crude_ticker]["change"]
            scores["crude"] = np.clip(crude_chg / 0.03, -1, 1) * 0.10

        # Dollar Index — strong dollar = outflows from EM = bearish for NSE
        dxy_ticker = GLOBAL_INDICES.get("DOLLAR_INDEX", "DX-Y.NYB")
        if dxy_ticker in self._data:
            dxy_chg = self._data[dxy_ticker]["change"]
            scores["dxy"] = np.clip(-dxy_chg / 0.01, -1, 1) * 0.15

        # Nikkei
        nk_ticker = GLOBAL_INDICES.get("NIKKEI", "^N225")
        if nk_ticker in self._data:
            nk_chg = self._data[nk_ticker]["change"]
            scores["nikkei"] = np.clip(nk_chg / 0.02, -1, 1) * 0.10

        self.sentiment_score = float(np.sum(list(scores.values())))
        self.sentiment_score = np.clip(self.sentiment_score, -1, 1)

    def _compute_correlations(self):
        """Rolling 30-day correlation of each global index with Nifty."""
        nifty_ticker = GLOBAL_INDICES.get("SGX_NIFTY", "^NSEI")
        nifty_df = self._daily.get(nifty_ticker, pd.DataFrame())
        if nifty_df.empty:
            return

        nifty_ret = nifty_df["Close"].pct_change().dropna()
        for name, ticker in GLOBAL_INDICES.items():
            try:
                df = self._daily.get(ticker, pd.DataFrame())
                if df.empty:
                    continue
                idx_ret = df["Close"].pct_change().dropna()
                aligned  = pd.concat([nifty_ret, idx_ret], axis=1, join="inner").dropna()
                if len(aligned) < 10:
                    continue
                corr = aligned.iloc[:, 0].corr(aligned.iloc[:, 1])
                self.correlations[name] = round(float(corr), 3)
            except Exception:
                pass

    # ── Public API ────────────────────────────────────────────────────────────

    def get_sentiment(self) -> dict:
        """Return sentiment score and emoji label."""
        if self.sentiment_score > 0.3:
            label, emoji = "BULLISH", "🟢"
        elif self.sentiment_score < -0.3:
            label, emoji = "BEARISH", "🔴"
        else:
            label, emoji = "NEUTRAL", "🟡"

        return {
            "score":   round(self.sentiment_score, 3),
            "label":   label,
            "emoji":   emoji,
            "display": f"{emoji} Global: {label} ({self.sentiment_score:+.2f})",
        }

    def get_trade_bias(self) -> str:
        """
        Returns LONG_BIAS | SHORT_BIAS | NEUTRAL
        Used to filter signals: in a bearish global environment,
        prefer short signals (or skip weak longs).
        """
        s = self.sentiment_score
        if s > 0.25:
            return "LONG_BIAS"
        elif s < -0.25:
            return "SHORT_BIAS"
        return "NEUTRAL"

    def get_nifty_correlations(self) -> dict:
        return self.correlations

    def get_market_snapshot(self) -> list[dict]:
        """Formatted snapshot of key global markets."""
        rows = []
        labels = {
            "ES=F":      "S&P 500 Fut",
            "NQ=F":      "Nasdaq Fut",
            "^VIX":      "VIX",
            "GC=F":      "Gold",
            "CL=F":      "Crude Oil",
            "DX-Y.NYB":  "Dollar Index",
            "^N225":     "Nikkei",
        }
        for ticker, label in labels.items():
            d = self._data.get(ticker)
            if not d:
                continue
            chg_pct = d["change"] * 100
            arrow   = "↑" if chg_pct >= 0 else "↓"
            rows.append({
                "name":   label,
                "last":   round(d["last"], 2),
                "change": f"{arrow} {abs(chg_pct):.2f}%",
                "bias":   "bull" if chg_pct > 0 else "bear",
            })
        return rows

    def needs_refresh(self) -> bool:
        if self._last_refresh is None:
            return True
        elapsed = (datetime.now() - self._last_refresh).total_seconds() / 60
        return elapsed >= self.REFRESH_MINUTES

    def get_pre_market_signal(self) -> dict:
        """
        Combines all signals into a pre-market go/no-go recommendation.
        Called at 9:00 AM before market opens.
        """
        sentiment = self.get_sentiment()
        bias      = self.get_trade_bias()
        snapshot  = self.get_market_snapshot()

        # Gap-up / Gap-down detection via SGX Nifty
        sgx_ticker = GLOBAL_INDICES.get("SGX_NIFTY", "^NSEI")
        sgx_data   = self._data.get(sgx_ticker, {})
        sgx_change = sgx_data.get("change", 0) * 100

        if sgx_change > 0.5:
            gap = f"GAP-UP ~{sgx_change:.1f}%"
        elif sgx_change < -0.5:
            gap = f"GAP-DOWN ~{abs(sgx_change):.1f}%"
        else:
            gap = "FLAT OPEN"

        return {
            "sentiment":   sentiment,
            "bias":        bias,
            "gap":         gap,
            "vix_level":   self._data.get("^VIX", {}).get("last", "N/A"),
            "markets":     snapshot,
            "correlations": self.correlations,
        }
