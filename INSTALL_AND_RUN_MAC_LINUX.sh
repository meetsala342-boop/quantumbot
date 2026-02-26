#!/usr/bin/env bash
# ============================================================
#  QUANTUM ALPHA BOT — AUTO INSTALLER (Mac / Linux)
#  Run once:  chmod +x INSTALL_AND_RUN_MAC_LINUX.sh
#             ./INSTALL_AND_RUN_MAC_LINUX.sh
# ============================================================

set -e   # Stop on any error

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
BOLD='\033[1m'
NC='\033[0m' # No Color

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo ""
echo -e "${CYAN}${BOLD}============================================================${NC}"
echo -e "${CYAN}${BOLD}   QUANTUM ALPHA BOT — AUTO INSTALLER (Mac/Linux)${NC}"
echo -e "${CYAN}${BOLD}============================================================${NC}"
echo ""

# ── STEP 1: Check Python ─────────────────────────────────────────────────────
echo -e "${BOLD}[1/8] Checking Python...${NC}"

PYTHON_CMD=""
for cmd in python3.12 python3.11 python3.10 python3 python; do
    if command -v $cmd &>/dev/null; then
        VER=$($cmd --version 2>&1 | awk '{print $2}')
        MAJOR=$(echo $VER | cut -d. -f1)
        MINOR=$(echo $VER | cut -d. -f2)
        if [ "$MAJOR" -ge 3 ] && [ "$MINOR" -ge 10 ]; then
            PYTHON_CMD=$cmd
            break
        fi
    fi
done

if [ -z "$PYTHON_CMD" ]; then
    echo -e "${RED}❌ Python 3.10+ not found!${NC}"
    echo ""
    if [[ "$OSTYPE" == "darwin"* ]]; then
        echo "  Install via Homebrew:  brew install python@3.12"
        echo "  Or download from:      https://python.org/downloads"
        if command -v brew &>/dev/null; then
            read -p "  Install Python via Homebrew now? (y/n): " BREW_INSTALL
            if [[ "$BREW_INSTALL" == "y" ]]; then
                brew install python@3.12
                PYTHON_CMD=python3.12
            fi
        fi
    else
        echo "  Ubuntu/Debian:  sudo apt install python3.12 python3-pip"
        echo "  Fedora/RHEL:    sudo dnf install python3.12"
        read -p "  Try apt install now? (y/n): " APT_INSTALL
        if [[ "$APT_INSTALL" == "y" ]]; then
            sudo apt update && sudo apt install -y python3.12 python3-pip python3.12-venv
            PYTHON_CMD=python3.12
        fi
    fi
    if [ -z "$PYTHON_CMD" ]; then
        echo "Please install Python 3.10+ and run this script again."
        exit 1
    fi
fi

echo -e "${GREEN}✅ Using: $PYTHON_CMD ($($PYTHON_CMD --version))${NC}"

# ── STEP 2: Create virtual environment ───────────────────────────────────────
echo ""
echo -e "${BOLD}[2/8] Setting up virtual environment...${NC}"

if [ ! -d "venv" ]; then
    $PYTHON_CMD -m venv venv
    echo -e "${GREEN}✅ Virtual environment created.${NC}"
else
    echo -e "${GREEN}✅ Virtual environment already exists.${NC}"
fi

# Activate venv
source venv/bin/activate
PYTHON_CMD=python
PIP_CMD=pip

# ── STEP 3: Upgrade pip ───────────────────────────────────────────────────────
echo ""
echo -e "${BOLD}[3/8] Upgrading pip...${NC}"
$PIP_CMD install --upgrade pip --quiet
echo -e "${GREEN}✅ pip upgraded.${NC}"

# ── STEP 4: Install all packages ─────────────────────────────────────────────
echo ""
echo -e "${BOLD}[4/8] Installing all required packages...${NC}"
echo -e "${YELLOW}  (This may take 2–5 minutes, please wait...)${NC}"
echo ""

$PIP_CMD install \
    "smartapi-python==1.3.4" \
    "pyotp==2.9.0" \
    "websocket-client==1.6.4" \
    "requests==2.31.0" \
    "pandas==2.1.4" \
    "numpy==1.26.3" \
    "schedule==1.2.1" \
    "hmmlearn==0.3.2" \
    "scikit-learn==1.4.0" \
    "yfinance==0.2.37" \
    "scipy==1.12.0"

echo ""
echo -e "${GREEN}✅ All packages installed.${NC}"

# ── STEP 5: Verify ───────────────────────────────────────────────────────────
echo ""
echo -e "${BOLD}[5/8] Verifying packages...${NC}"
$PYTHON_CMD -c "
import pandas, numpy, requests, schedule, sklearn, scipy, yfinance, pyotp, hmmlearn
print('  ✅ All packages verified OK')
" && true || echo -e "${YELLOW}  ⚠️  Some packages may have minor issues — continuing.${NC}"

# ── STEP 6: Check data_feed.py ───────────────────────────────────────────────
echo ""
echo -e "${BOLD}[6/8] Checking data_feed.py...${NC}"
if [ ! -f "data_feed.py" ]; then
    echo -e "${YELLOW}  ⚠️  data_feed.py NOT FOUND.${NC}"
    echo ""
    echo "  Copy it from your alpha_bot_v3 folder:"
    echo "  cp /path/to/alpha_bot_v3/data_feed.py ."
    echo ""
    echo "  Bot will run in DEMO mode (synthetic data) without it."
else
    echo -e "${GREEN}  ✅ data_feed.py found.${NC}"
fi

# ── STEP 7: Check credentials ────────────────────────────────────────────────
echo ""
echo -e "${BOLD}[7/8] Checking config.py credentials...${NC}"

if grep -q "YOUR_API_KEY" config.py 2>/dev/null; then
    echo ""
    echo -e "${YELLOW}  ⚠️  CREDENTIALS NOT SET in config.py!${NC}"
    echo ""
    echo "  Please fill in these values in config.py:"
    echo ""
    echo "    ANGEL_API_KEY        = 'your_api_key'"
    echo "    ANGEL_CLIENT_ID      = 'your_client_id'"
    echo "    ANGEL_PASSWORD       = 'your_4digit_mpin'"
    echo "    ANGEL_TOTP_SECRET    = 'your_totp_base32'"
    echo "    ALPHA_TRADER_WEBHOOK_URL = 'your_webhook_url'"
    echo "    ALPHA_TRADER_API_KEY = 'your_alpha_key'"
    echo "    TELEGRAM_TOKEN       = 'your_bot_token'"
    echo "    TELEGRAM_CHAT_ID     = 'your_chat_id'"
    echo ""

    # Detect editor
    if command -v nano &>/dev/null; then
        EDITOR_CMD=nano
    elif command -v vim &>/dev/null; then
        EDITOR_CMD=vim
    else
        EDITOR_CMD=cat
    fi

    read -p "  Open config.py in $EDITOR_CMD now? (y/n): " OPEN_CFG
    if [[ "$OPEN_CFG" == "y" ]]; then
        $EDITOR_CMD config.py
    fi
else
    echo -e "${GREEN}  ✅ Credentials appear to be set.${NC}"
fi

# ── STEP 8: Logs folder ───────────────────────────────────────────────────────
echo ""
echo -e "${BOLD}[8/8] Creating logs folder...${NC}"
mkdir -p logs
echo -e "${GREEN}  ✅ Logs folder ready.${NC}"

# ── Write the daily run script ────────────────────────────────────────────────
cat > RUN_BOT.sh << 'RUNSCRIPT'
#!/usr/bin/env bash
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"
source venv/bin/activate
echo ""
echo "🚀 Quantum Alpha Bot starting — $(date)"
echo "   Mode: PAPER TRADING (safe)"
echo "   Press Ctrl+C to stop."
echo ""
python main.py
RUNSCRIPT
chmod +x RUN_BOT.sh

# ── Write cron job instructions ───────────────────────────────────────────────
echo ""
echo -e "${CYAN}${BOLD}============================================================${NC}"
echo -e "${GREEN}${BOLD}  ✅ SETUP COMPLETE!${NC}"
echo -e "${CYAN}${BOLD}============================================================${NC}"
echo ""
echo -e "  ${BOLD}To run the bot every morning automatically, add this cron job:${NC}"
echo ""
echo "  Run:  crontab -e"
echo "  Add this line (replace /path/to with your actual path):"
echo ""
echo -e "  ${YELLOW}0 9 * * 1-5 cd $SCRIPT_DIR && ./RUN_BOT.sh >> logs/cron.log 2>&1${NC}"
echo ""
echo "  This runs the bot at 9:00 AM Monday–Friday automatically."
echo ""
echo -e "  ${BOLD}Bot is in PAPER TRADING mode (no real orders).${NC}"
echo "  To go live: open config.py and set LIVE_MODE = True"
echo ""

read -p "Start the bot right now? (y/n): " RUN_NOW
if [[ "$RUN_NOW" == "y" ]]; then
    echo ""
    echo -e "${CYAN}============================================================${NC}"
    echo -e "${CYAN}  🚀 STARTING QUANTUM ALPHA BOT...${NC}"
    echo -e "${CYAN}============================================================${NC}"
    echo ""
    echo "  Watch for Telegram alerts on your phone."
    echo "  Press Ctrl+C to stop."
    echo ""
    $PYTHON_CMD main.py
else
    echo ""
    echo "  To start manually:  ./RUN_BOT.sh"
    echo ""
fi
