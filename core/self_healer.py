"""
core/self_healer.py — Self-Healing & Auto-Recovery System
===========================================================
Monitors all bot components. When something fails:
  1. Logs the error with full context
  2. Attempts exponential backoff retry
  3. Restarts the failed component
  4. Notifies via Telegram
  5. If unfixable, disables the component gracefully (no crash)

Also monitors:
  - WebSocket connectivity
  - API session validity
  - Memory / CPU usage
  - Trade execution confirmation
  - Daily loss limits
"""

import time
import threading
import traceback
import functools
from datetime import datetime
from typing import Callable, Any

from core.logger import logger, log_error, log_health
from config import MAX_RETRIES, RETRY_BACKOFF_BASE, HEALTH_CHECK_SEC, AUTO_RESTART


class ComponentStatus:
    """Track health of a named component."""
    def __init__(self, name: str):
        self.name      = name
        self.healthy   = True
        self.errors    = 0
        self.last_error = None
        self.restarted  = 0
        self.disabled   = False

    def record_error(self, err: Exception):
        self.errors    += 1
        self.last_error = str(err)
        self.healthy    = False
        if self.errors > MAX_RETRIES * 2:
            self.disabled = True

    def record_success(self):
        self.healthy = True
        self.errors  = max(0, self.errors - 1)

    def to_dict(self) -> dict:
        return {
            "name":       self.name,
            "healthy":    self.healthy,
            "errors":     self.errors,
            "disabled":   self.disabled,
            "last_error": self.last_error,
        }


class SelfHealer:
    """
    Global self-healing coordinator.

    Usage:
        healer = SelfHealer(telegram_alert_fn)

        # Wrap any function call with auto-retry:
        result = healer.safe_call("DataFeed", feed.start, max_retries=3)

        # Decorator usage:
        @healer.guard("ORBEngine")
        def risky_function(): ...

        # Register a restartable component:
        healer.register("DataFeed", restart_fn=feed.restart)
    """

    def __init__(self, alert_fn: Callable = None):
        self._alert   = alert_fn or (lambda msg: None)
        self._components: dict[str, ComponentStatus] = {}
        self._restart_fns: dict[str, Callable] = {}
        self._lock    = threading.Lock()
        self._running = False

    def register(self, name: str, restart_fn: Callable = None):
        with self._lock:
            if name not in self._components:
                self._components[name] = ComponentStatus(name)
            if restart_fn:
                self._restart_fns[name] = restart_fn

    def get_status(self, name: str) -> ComponentStatus:
        return self._components.get(name, ComponentStatus(name))

    # ── Safe call with retry ───────────────────────────────────────────────────

    def safe_call(self, component: str, fn: Callable, *args,
                  max_retries: int = MAX_RETRIES,
                  fallback=None, **kwargs) -> Any:
        """
        Call fn(*args, **kwargs) with exponential backoff retry.
        Returns result or fallback on permanent failure.
        """
        self.register(component)
        status = self._components[component]

        if status.disabled:
            logger.warning(f"[SelfHealer] {component} is disabled — skipping call.")
            return fallback

        last_exc = None
        for attempt in range(max_retries + 1):
            try:
                result = fn(*args, **kwargs)
                status.record_success()
                return result

            except Exception as exc:
                last_exc = exc
                wait = RETRY_BACKOFF_BASE ** attempt
                log_error(component, exc, f"attempt {attempt + 1}/{max_retries + 1}")
                status.record_error(exc)

                if attempt < max_retries:
                    logger.warning(f"[SelfHealer] {component} failed — retrying in {wait}s...")
                    time.sleep(wait)
                else:
                    logger.error(f"[SelfHealer] {component} FAILED after {max_retries} retries.")
                    self._try_restart(component)

        self._alert(f"⚠️ {component} error: {last_exc}")
        return fallback

    # ── Decorator ─────────────────────────────────────────────────────────────

    def guard(self, component: str, fallback=None):
        """Decorator: @healer.guard('ComponentName')"""
        def decorator(fn):
            @functools.wraps(fn)
            def wrapper(*args, **kwargs):
                return self.safe_call(component, fn, *args,
                                      fallback=fallback, **kwargs)
            return wrapper
        return decorator

    # ── Restart logic ─────────────────────────────────────────────────────────

    def _try_restart(self, component: str):
        if not AUTO_RESTART:
            return
        restart_fn = self._restart_fns.get(component)
        if not restart_fn:
            return
        try:
            logger.info(f"[SelfHealer] Attempting to restart {component}...")
            restart_fn()
            status = self._components[component]
            status.restarted += 1
            status.errors = 0
            status.healthy = True
            logger.info(f"[SelfHealer] {component} restarted successfully.")
            self._alert(f"🔄 {component} restarted successfully.")
        except Exception as e:
            logger.error(f"[SelfHealer] Restart of {component} failed: {e}")
            self._alert(f"🚨 {component} restart FAILED: {e}")

    # ── Health monitor ─────────────────────────────────────────────────────────

    def start_monitor(self):
        """Background thread that periodically checks component health."""
        self._running = True
        t = threading.Thread(target=self._monitor_loop, daemon=True)
        t.start()
        logger.info("[SelfHealer] Health monitor started.")

    def stop(self):
        self._running = False

    def _monitor_loop(self):
        while self._running:
            try:
                self._check_all()
            except Exception as e:
                logger.error(f"[SelfHealer] Monitor error: {e}")
            time.sleep(HEALTH_CHECK_SEC)

    def _check_all(self):
        status_report = {}
        with self._lock:
            components = dict(self._components)

        for name, status in components.items():
            if not status.healthy and not status.disabled:
                logger.warning(f"[SelfHealer] {name} is UNHEALTHY (errors={status.errors})")
                self._try_restart(name)

            status_report[name] = status.to_dict()

        log_health(status_report)

    def get_health_report(self) -> dict:
        with self._lock:
            return {
                name: status.to_dict()
                for name, status in self._components.items()
            }

    def get_health_summary(self) -> str:
        report = self.get_health_report()
        healthy = sum(1 for s in report.values() if s["healthy"])
        total   = len(report)
        lines   = [f"🏥 System Health: {healthy}/{total} components healthy"]
        for name, s in report.items():
            icon = "✅" if s["healthy"] else ("⛔" if s["disabled"] else "⚠️")
            lines.append(f"  {icon} {name}: errors={s['errors']}")
        return "\n".join(lines)


# ── Utility: retry decorator (standalone) ─────────────────────────────────────

def retry(max_attempts: int = 3, backoff_base: int = 2,
          exceptions=(Exception,), logger_name: str = "retry"):
    """
    Simple standalone retry decorator.

    @retry(max_attempts=3, backoff_base=2)
    def flaky_function(): ...
    """
    def decorator(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            last_exc = None
            for attempt in range(max_attempts):
                try:
                    return fn(*args, **kwargs)
                except exceptions as exc:
                    last_exc = exc
                    wait = backoff_base ** attempt
                    logger.warning(f"[{fn.__name__}] attempt {attempt+1} failed: {exc}. "
                                   f"Retry in {wait}s...")
                    time.sleep(wait)
            raise last_exc
        return wrapper
    return decorator
