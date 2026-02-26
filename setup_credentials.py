#!/usr/bin/env python3
"""
setup_credentials.py — Interactive credential setup wizard
Run this once to fill in your config.py automatically.
Usage: python setup_credentials.py
"""

import re
from pathlib import Path

CONFIG_FILE = Path(__file__).parent / "config.py"

CYAN  = "\033[0;36m"
GREEN = "\033[0;32m"
YELLOW= "\033[1;33m"
RED   = "\033[0;31m"
BOLD  = "\033[1m"
NC    = "\033[0m"

def p(msg, color=NC):
    print(f"{color}{msg}{NC}")

def ask(prompt, secret=False):
    import getpass
    if secret:
        return getpass.getpass(f"  {BOLD}{prompt}:{NC} ")
    val = input(f"  {BOLD}{prompt}:{NC} ").strip()
    return val

def main():
    print()
    p("============================================================", CYAN)
    p("   QUANTUM ALPHA BOT — CREDENTIAL SETUP WIZARD", CYAN)
    p("============================================================", CYAN)
    print()
    p("This wizard fills in your config.py automatically.", YELLOW)
    p("Your credentials are saved ONLY on your computer.", YELLOW)
    print()

    creds = {}

    # ── Angel One ────────────────────────────────────────────────────────────
    p("── ANGEL ONE SmartAPI ──", BOLD)
    p("  Get these from: smartapi.angelbroking.com → My Apps", YELLOW)
    print()
    creds["ANGEL_API_KEY"]     = ask("Angel One API Key")
    creds["ANGEL_CLIENT_ID"]   = ask("Angel One Client ID (login ID, e.g. A123456)")
    creds["ANGEL_PASSWORD"]    = ask("Angel One MPIN (4-digit)", secret=True)
    creds["ANGEL_TOTP_SECRET"] = ask("TOTP Base32 Secret (from SmartAPI TOTP setup)", secret=True)
    print()

    # ── Alpha Trader ─────────────────────────────────────────────────────────
    p("── ALPHA TRADER ──", BOLD)
    p("  Get these from your Alpha Trader dashboard.", YELLOW)
    print()
    creds["ALPHA_TRADER_WEBHOOK_URL"] = ask("Alpha Trader Webhook URL")
    creds["ALPHA_TRADER_API_KEY"]     = ask("Alpha Trader API Key", secret=True)
    print()

    # ── Telegram ─────────────────────────────────────────────────────────────
    p("── TELEGRAM ──", BOLD)
    p("  1. Message @BotFather → /newbot → copy token", YELLOW)
    p("  2. Message @userinfobot → copy your chat ID", YELLOW)
    print()
    creds["TELEGRAM_TOKEN"]   = ask("Telegram Bot Token")
    creds["TELEGRAM_CHAT_ID"] = ask("Telegram Chat ID")
    print()

    # ── Capital ───────────────────────────────────────────────────────────────
    p("── CAPITAL ──", BOLD)
    cap_input = ask("Your trading capital in ₹ (e.g. 2000000 for ₹20L, press Enter for ₹20L default)")
    creds["TOTAL_CAPITAL"] = cap_input if cap_input else "2000000"
    print()

    # ── Live mode ─────────────────────────────────────────────────────────────
    p("── TRADING MODE ──", BOLD)
    live_inp = ask("Enable LIVE trading? Type 'yes' to go live, Enter for PAPER (recommended)").lower()
    creds["LIVE_MODE"] = "True" if live_inp == "yes" else "False"
    print()

    # ── Preview ───────────────────────────────────────────────────────────────
    p("── Preview of what will be saved ──", BOLD)
    for k, v in creds.items():
        masked = v if k not in ("ANGEL_PASSWORD","ANGEL_TOTP_SECRET","ALPHA_TRADER_API_KEY",
                                 "TELEGRAM_TOKEN") else v[:4] + "****"
        print(f"  {k} = {masked}")
    print()

    confirm = ask("Save these to config.py? (yes/no)").lower()
    if confirm != "yes":
        p("Cancelled — nothing saved.", RED)
        return

    # ── Read config.py and replace values ────────────────────────────────────
    if not CONFIG_FILE.exists():
        p(f"❌ config.py not found at {CONFIG_FILE}", RED)
        return

    content = CONFIG_FILE.read_text()

    replacements = {
        'ANGEL_API_KEY':             f'"{creds["ANGEL_API_KEY"]}"',
        'ANGEL_CLIENT_ID':           f'"{creds["ANGEL_CLIENT_ID"]}"',
        'ANGEL_PASSWORD':            f'"{creds["ANGEL_PASSWORD"]}"',
        'ANGEL_TOTP_SECRET':         f'"{creds["ANGEL_TOTP_SECRET"]}"',
        'ALPHA_TRADER_WEBHOOK_URL':  f'"{creds["ALPHA_TRADER_WEBHOOK_URL"]}"',
        'ALPHA_TRADER_API_KEY':      f'"{creds["ALPHA_TRADER_API_KEY"]}"',
        'TELEGRAM_TOKEN':            f'"{creds["TELEGRAM_TOKEN"]}"',
        'TELEGRAM_CHAT_ID':          f'"{creds["TELEGRAM_CHAT_ID"]}"',
        'TOTAL_CAPITAL':             creds["TOTAL_CAPITAL"],
        'LIVE_MODE':                 creds["LIVE_MODE"],
    }

    for key, new_val in replacements.items():
        if key == "TOTAL_CAPITAL":
            pattern = rf'(^TOTAL_CAPITAL\s*=\s*).*'
        elif key == "LIVE_MODE":
            pattern = rf'(^LIVE_MODE\s*=\s*).*'
        else:
            pattern = rf'(^{key}\s*=\s*).*'
        content = re.sub(pattern, rf'\g<1>{new_val}', content, flags=re.MULTILINE)

    CONFIG_FILE.write_text(content)

    print()
    p("✅ config.py updated successfully!", GREEN)
    print()
    p("Next steps:", BOLD)
    if Path("INSTALL_AND_RUN_WINDOWS.bat").exists():
        p("  Windows: double-click RUN_BOT_WINDOWS.bat", YELLOW)
    else:
        p("  Mac/Linux: ./RUN_BOT.sh", YELLOW)
    p("  Run at 9:00 AM IST on weekdays.", YELLOW)
    print()

if __name__ == "__main__":
    main()
