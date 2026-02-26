#!/usr/bin/env bash
# Daily run script — use this every morning after setup is done
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"
source venv/bin/activate 2>/dev/null || true
echo ""
echo "🚀 Quantum Alpha Bot starting — $(date)"
echo "   Press Ctrl+C to stop. Bot auto-shuts at 3:30 PM IST."
echo ""
python main.py
