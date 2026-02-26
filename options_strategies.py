import datetime, logging, schedule, time
import pyotp

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(message)s")
logger = logging.getLogger("OptionsBot")

PAPER_MODE = True
PAPER_TRADES = []

INDICES = {
    "NIFTY":     {"lot_size": 50},
    "BANKNIFTY": {"lot_size": 15},
    "SENSEX":    {"lot_size": 10},
}

def is_market_open():
    now = datetime.datetime.now().time()
    if datetime.datetime.now().weekday() >= 5:
        return False
    return datetime.time(9,15) <= now <= datetime.time(15,20)

def get_atm(spot, step=50):
    return round(spot/step)*step

def log_trade(strategy, index, net, profit, loss):
    logger.info(f"PAPER | {strategy} | {index} | Premium: {net:.0f} | Max Profit: {profit:.0f} | Max Loss: {loss:.0f}")
    PAPER_TRADES.append({"strategy":strategy,"index":index,"pnl":0})

def iron_condor(index, spot):
    atm = get_atm(spot)
    ls = INDICES[index]["lot_size"]
    net = spot*0.004*ls*2
    log_trade("Iron Condor", index, net, net, (100-net/ls)*ls)

def bull_call_spread(index, spot):
    atm = get_atm(spot)
    ls = INDICES[index]["lot_size"]
    net = (spot*0.012 - spot*0.006)*ls
    log_trade("Bull Call Spread", index, net, (100-net/ls)*ls, net)

def bear_put_spread(index, spot):
    atm = get_atm(spot)
    ls = INDICES[index]["lot_size"]
    net = (spot*0.012 - spot*0.006)*ls
    log_trade("Bear Put Spread", index, net, (100-net/ls)*ls, net)

def straddle(index, spot):
    atm = get_atm(spot)
    ls = INDICES[index]["lot_size"]
    net = spot*0.03*ls
    log_trade("Straddle", index, net, 999999, net)

def ratio_spread(index, spot):
    atm = get_atm(spot)
    ls = INDICES[index]["lot_size"]
    net = (spot*0.007*4 - spot*0.015)*ls
    log_trade("Ratio Spread 1:4", index, net, net+100*ls, net*3)

def scan():
    if not is_market_open():
        logger.info("Market closed. Waiting...")
        return
    spots = {"NIFTY":22500,"BANKNIFTY":48000,"SENSEX":74000}
    for idx, spot in spots.items():
        ratio_spread(idx, spot)
        iron_condor(idx, spot)

logger.info("Options Bot Started - PAPER MODE")
scan()
schedule.every(30).minutes.do(scan)
while True:
    schedule.run_pending()
    time.sleep(1)
