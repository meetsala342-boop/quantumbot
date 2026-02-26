"""
execution/order_executor.py — Alpha Trader Webhook Order Execution
===================================================================
Paper mode: logs trades, simulates fills.
Live mode:  POSTs to Alpha Trader webhook.
"""

import requests
from datetime import datetime
from core.logger import logger, log_trade
from config import (ALPHA_TRADER_WEBHOOK_URL, ALPHA_TRADER_API_KEY, LIVE_MODE)


class OrderExecutor:
    def __init__(self, risk_manager):
        self.risk = risk_manager

    def _post_webhook(self, payload: dict) -> bool:
        if not LIVE_MODE:
            logger.info(f"[PAPER] Order: {payload}")
            return True
        if not ALPHA_TRADER_WEBHOOK_URL or ALPHA_TRADER_WEBHOOK_URL == "YOUR_WEBHOOK_URL":
            logger.warning("Alpha Trader webhook not configured.")
            return False
        try:
            r = requests.post(
                ALPHA_TRADER_WEBHOOK_URL,
                json=payload,
                headers={"Authorization": f"Bearer {ALPHA_TRADER_API_KEY}"},
                timeout=10
            )
            if r.status_code == 200:
                logger.info(f"Order sent: {payload.get('symbol')} {payload.get('action')}")
                return True
            logger.error(f"Webhook error {r.status_code}: {r.text[:200]}")
            return False
        except Exception as e:
            logger.error(f"Webhook POST failed: {e}")
            return False

    def _build_payload(self, symbol: str, action: str, qty: int,
                        price: float = None, sl: float = None,
                        target: float = None) -> dict:
        """
        Build Alpha Trader webhook payload.
        ⚠️ Match field names exactly to your Alpha Trader docs!
        """
        payload = {
            "symbol":    symbol,
            "action":    action,         # BUY | SELL
            "quantity":  qty,
            "orderType": "MARKET",
            "exchange":  "NSE",
            "product":   "MIS",          # Intraday
            "timestamp": datetime.now().isoformat(),
        }
        if sl:
            payload["stopLoss"] = round(sl, 2)
        if target:
            payload["target"] = round(target, 2)
        return payload

    def place_entry(self, signal, qty: int, t1: float, t2: float, t3: float):
        action = "BUY" if signal.direction == "LONG" else "SELL"
        payload = self._build_payload(
            signal.symbol, action, qty,
            price=signal.entry, sl=signal.sl, target=t1
        )
        success = self._post_webhook(payload)
        if success:
            self.risk.open_position(signal, qty, signal.atr * qty, t1, t2, t3)
        return success

    def place_partial_exit(self, symbol: str, price: float, qty: int,
                            portion: str, direction: str):
        action = "SELL" if direction == "LONG" else "BUY"
        payload = self._build_payload(symbol, action, qty, price=price)
        return self._post_webhook(payload)

    def place_exit(self, symbol: str, price: float, qty: int, direction: str):
        action = "SELL" if direction == "LONG" else "BUY"
        payload = self._build_payload(symbol, action, qty, price=price)
        return self._post_webhook(payload)

    def squareoff_all(self, ltp_map: dict):
        positions = dict(self.risk.positions)
        for sym, pos in positions.items():
            ltp = ltp_map.get(sym, pos.entry)
            self.place_exit(sym, ltp, pos.qty, pos.direction)
        self.risk.squareoff_all(ltp_map)
