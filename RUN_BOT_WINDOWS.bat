@echo off
title Quantum Alpha Bot — RUNNING
color 0A
echo.
echo ============================================================
echo   🚀 QUANTUM ALPHA BOT — STARTING
echo ============================================================
echo.
echo  Mode: PAPER TRADING (safe)
echo  Press Ctrl+C to stop at any time.
echo  Bot auto-shuts down at 3:30 PM IST.
echo.
cd /d "%~dp0"
python main.py
pause
