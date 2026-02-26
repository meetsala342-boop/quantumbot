import time, pyotp, logging, threading
from datetime import datetime
from SmartApi import SmartConnect
from SmartApi.smartWebSocketV2 import SmartWebSocketV2

API_KEY     = "ZDNSqh6r"
CLIENT_ID   = "M58430712"
PASSWORD    = "1234"
TOTP_SECRET = "QAKS22XNAUE4F7COOGUBGJOHEU"

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(message)s")
log = logging.getLogger()
results = {"auth":False,"websocket":False,"tick_received":False,"first_tick_time":None,"first_tick_data":None}

def run_diagnostic():
    log.info("STEP 1: Testing Authentication...")
    try:
        obj  = SmartConnect(api_key=API_KEY)
        totp = pyotp.TOTP(TOTP_SECRET).now()
        data = obj.generateSession(CLIENT_ID, PASSWORD, totp)
        if data["status"]:
            global auth_token, feed_token, sws
            auth_token = data["data"]["jwtToken"]
            feed_token = obj.getfeedToken()
            results["auth"] = True
            log.info("   AUTH: SUCCESS")
        else:
            log.error("   AUTH: FAILED -> " + str(data["message"]))
            print_report(); return
    except Exception as e:
        log.error("   AUTH: EXCEPTION -> " + str(e))
        print_report(); return
    log.info("STEP 2: Testing WebSocket...")
    def on_open(ws):
        results["websocket"] = True
        log.info("   WEBSOCKET: CONNECTED")
        log.info("STEP 3: Waiting for Live Tick (15 seconds)...")
        sws.subscribe("diag", 1, [{"exchangeType": 1, "tokens": ["26000"]}])
    def on_data(ws, message):
        if not results["tick_received"]:
            results["tick_received"]   = True
            results["first_tick_time"] = datetime.now().strftime("%H:%M:%S")
            results["first_tick_data"] = message
            ltp = message.get("last_traded_price", 0) / 100
            log.info("   LIVE TICK RECEIVED! NIFTY LTP = Rs." + str(ltp))
    def on_error(ws, error):
        log.error("   WEBSOCKET ERROR -> " + str(error))
    def on_close(ws):
        log.warning("   WEBSOCKET CLOSED")
    try:
        sws = SmartWebSocketV2(auth_token, API_KEY, CLIENT_ID, feed_token)
        sws.on_open=on_open; sws.on_data=on_data; sws.on_error=on_error; sws.on_close=on_close
        threading.Thread(target=sws.connect, daemon=True).start()
        for _ in range(15):
            time.sleep(1)
            if results["tick_received"]: break
    except Exception as e:
        log.error("   WEBSOCKET EXCEPTION -> " + str(e))
    print_report()

def print_report():
    print("="*50)
    print("   QUANTUM BOT DIAGNOSTIC REPORT")
    print("="*50)
    print("  Authentication : " + ("PASS" if results["auth"] else "FAIL"))
    print("  WebSocket      : " + ("PASS" if results["websocket"] else "FAIL"))
    print("  Live Tick      : " + ("PASS" if results["tick_received"] else "FAIL"))
    if results["tick_received"]:
        ltp = results["first_tick_data"].get("last_traded_price", 0) / 100
        print("  NIFTY LTP      : Rs." + str(ltp))
        print("  Received At    : " + str(results["first_tick_time"]))
        print("  STATUS: BOT IS CONNECTED TO LIVE NSE DATA ✅")
    else:
        print("  STATUS: BOT IS NOT RECEIVING LIVE DATA ❌")
        if not results["auth"]:
            print("  REASON: Authentication failed - check credentials")
        elif not results["websocket"]:
            print("  REASON: WebSocket blocked - check firewall/network")
        else:
            print("  REASON: Market may be closed (9:15AM-3:30PM IST weekdays)")
    print("="*50)

run_diagnostic()