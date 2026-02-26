@echo off
SETLOCAL ENABLEDELAYEDEXPANSION
title Quantum Alpha Bot — Auto Setup
color 0A

echo.
echo ============================================================
echo    QUANTUM ALPHA BOT — AUTO INSTALLER (Windows)
echo ============================================================
echo.

:: ── STEP 1: Check Python ────────────────────────────────────────────────────
echo [1/7] Checking Python installation...
python --version >nul 2>&1
IF %ERRORLEVEL% NEQ 0 (
    echo.
    echo  ❌ Python not found!
    echo.
    echo  Please install Python 3.10 or higher from:
    echo  https://www.python.org/downloads/
    echo.
    echo  IMPORTANT: During install, CHECK the box that says:
    echo  "Add Python to PATH"
    echo.
    echo  After installing Python, run this script again.
    echo.
    pause
    start https://www.python.org/downloads/
    exit /b 1
)
FOR /F "tokens=2 delims= " %%V IN ('python --version') DO SET PYVER=%%V
echo  ✅ Python %PYVER% found.

:: ── STEP 2: Upgrade pip ─────────────────────────────────────────────────────
echo.
echo [2/7] Upgrading pip...
python -m pip install --upgrade pip --quiet
echo  ✅ pip upgraded.

:: ── STEP 3: Install all packages ────────────────────────────────────────────
echo.
echo [3/7] Installing all required packages...
echo  (This may take 2-5 minutes, please wait...)
echo.

pip install ^
    smartapi-python==1.3.4 ^
    pyotp==2.9.0 ^
    websocket-client==1.6.4 ^
    requests==2.31.0 ^
    pandas==2.1.4 ^
    numpy==1.26.3 ^
    schedule==1.2.1 ^
    hmmlearn==0.3.2 ^
    scikit-learn==1.4.0 ^
    yfinance==0.2.37 ^
    scipy==1.12.0

IF %ERRORLEVEL% NEQ 0 (
    echo.
    echo  ❌ Package install failed! Check your internet connection.
    echo  Try running this script as Administrator (right-click → Run as Admin)
    pause
    exit /b 1
)
echo.
echo  ✅ All packages installed successfully.

:: ── STEP 4: Verify installs ─────────────────────────────────────────────────
echo.
echo [4/7] Verifying installations...
python -c "import pandas, numpy, requests, schedule, sklearn, scipy, yfinance, pyotp, hmmlearn; print('  ✅ All packages verified OK')"
IF %ERRORLEVEL% NEQ 0 (
    echo  ⚠️  Some packages may have issues. Continuing anyway...
)

:: ── STEP 5: Check for data_feed.py ─────────────────────────────────────────
echo.
echo [5/7] Checking for data_feed.py (Angel One feed)...
IF NOT EXIST "data_feed.py" (
    echo.
    echo  ⚠️  data_feed.py NOT FOUND in this folder.
    echo.
    echo  You need to copy data_feed.py from your alpha_bot_v3 folder.
    echo  The bot will run in DEMO mode without it (no live data).
    echo.
    echo  To fix: copy alpha_bot_v3\data_feed.py into this folder.
    echo.
) ELSE (
    echo  ✅ data_feed.py found.
)

:: ── STEP 6: Check config ────────────────────────────────────────────────────
echo.
echo [6/7] Checking config.py for credentials...
findstr /C:"YOUR_API_KEY" config.py >nul 2>&1
IF %ERRORLEVEL% EQU 0 (
    echo.
    echo  ⚠️  CREDENTIALS NOT SET in config.py!
    echo.
    echo  Opening config.py in Notepad — please fill in:
    echo    ANGEL_API_KEY
    echo    ANGEL_CLIENT_ID
    echo    ANGEL_PASSWORD  (your 4-digit MPIN)
    echo    ANGEL_TOTP_SECRET
    echo    ALPHA_TRADER_WEBHOOK_URL
    echo    ALPHA_TRADER_API_KEY
    echo    TELEGRAM_TOKEN
    echo    TELEGRAM_CHAT_ID
    echo.
    echo  Save the file when done, then press any key to continue.
    echo.
    notepad config.py
    pause
) ELSE (
    echo  ✅ Credentials appear to be set.
)

:: ── STEP 7: Create logs folder ──────────────────────────────────────────────
echo.
echo [7/7] Creating logs folder...
IF NOT EXIST "logs" mkdir logs
echo  ✅ Logs folder ready.

:: ── DONE — Ask to run ───────────────────────────────────────────────────────
echo.
echo ============================================================
echo   ✅ SETUP COMPLETE!
echo ============================================================
echo.
echo  Bot is configured for PAPER TRADING (safe, no real orders).
echo  To go live later: open config.py and set LIVE_MODE = True
echo.
echo  IMPORTANT: Run this bot at 9:00 AM IST on weekdays.
echo  The bot auto-shuts down at 3:30 PM.
echo.

set /p RUNOW="Start the bot now? (y/n): "
IF /I "%RUNOW%"=="y" (
    echo.
    echo ============================================================
    echo   🚀 STARTING QUANTUM ALPHA BOT...
    echo ============================================================
    echo.
    echo  Watch for Telegram alerts on your phone.
    echo  Press Ctrl+C to stop the bot at any time.
    echo.
    python main.py
) ELSE (
    echo.
    echo  To start the bot manually, run:
    echo     python main.py
    echo.
    echo  Or just double-click:  RUN_BOT.bat
    echo.
)

pause
