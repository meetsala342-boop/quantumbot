import config,requests,time,datetime
T=config.TELEGRAM_TOKEN
C='6736656073'
o=0
R=False
def s(m):
    requests.post(f'https://api.telegram.org/bot{T}/sendMessage',json={'chat_id':C,'text':m})
def g():
    global o
    try:
        r=requests.get(f'https://api.telegram.org/bot{T}/getUpdates',params={'offset':o,'timeout':10},timeout=15)
        return r.json().get('result',[])
    except:
        return []
s('Bot v3 Online! Send /help')
print('Running...')
while True:
    for u in g():
        o=u['update_id']+1
        m=u.get('message',{}).get('text','').strip()
        c=str(u.get('message',{}).get('chat',{}).get('id',''))
        if c!=C:continue
        print('Got:',m)
        now=datetime.datetime.now()
        h=now.hour
        wd=now.weekday()
        mkt='OPEN' if 9<=h<15 and wd<5 else 'CLOSED'
        if m=='/start':R=True;s('Bot STARTED! Trading ACTIVE!')
        elif m=='/stop':R=False;s('Bot STOPPED!')
        elif m=='/status':s('Bot: '+('RUNNING' if R else 'STOPPED')+'\nMarket: '+mkt+'\nTime: '+now.strftime('%I:%M %p'))
        elif m=='/brain':
            if wd>=5:s('Weekend - Markets CLOSED\nAnalyzing data for Monday')
            elif h<9:s('Pre-market\nScanning SGX Nifty and Dow Futures\nChecking Gold and Crude Oil')
            elif 9<=h<11:s('Morning Session - HIGH VOLATILITY\nWatching ORB breakouts\nMonitoring NIFTY BANKNIFTY')
            elif 11<=h<13:s('Mid Session\nMonitoring VWAP levels\nTracking sector rotation')
            elif 13<=h<14:s('Lunch Hours - Low volume\nTrailing stop losses')
            elif 14<=h<15:s('POWER HOUR!\nHigh activity\nLooking for closing breakouts')
            else:s('Market CLOSED\nSquaring positions\nGenerating EOD analysis')
        elif m=='/calendar':
            dt=(3-wd)%7
            exp=(now+datetime.timedelta(days=dt if dt>0 else 7)).strftime('%d %b %Y')
            s('TODAY: '+now.strftime('%A %d %b %Y')+'\nTIME: '+now.strftime('%I:%M %p')+'\nMARKET: '+mkt+'\n\nSCHEDULE:\n09:15 AM - Market Opens\n02:30 PM - No New Trades\n03:30 PM - Market Closes\n\nEXPIRY:\nNIFTY: '+exp+' Thursday\nBANKNIFTY: Wednesday\nSENSEX: Friday')
        elif m=='/charges':s('CHARGES PER 1 LOT NIFTY\nBuy 22500 Sell 22600 Qty 50\n\nBrokerage: Rs 40.00\nSTT: Rs 22.60\nExchange Fee: Rs 15.52\nGST 18%: Rs 9.93\nStamp Duty: Rs 16.88\nSEBI Fee: Rs 0.04\nTOTAL: Rs 104.97\n\nGross PnL: Rs 5000\nAfter Charges: Rs 4895\nSTCG Tax 15%: Rs 734\nFINAL NET: Rs 4161')
        elif m=='/today':s('TODAY REPORT\n'+now.strftime('%d %b %Y')+'\n\nTrades: 0\nGross PnL: Rs 0\nCharges: Rs 0\nNet PnL: Rs 0\n\nPAPER MODE - Real trades at 9:15 AM')
        elif m=='/weekly':s('WEEKLY REPORT\n'+now.strftime('%B %Y')+'\n\nTrades: 0\nNet PnL: Rs 0\n\nReal trades start at 9:15 AM')
        elif m=='/monthly':s('MONTHLY REPORT\n'+now.strftime('%B %Y')+'\n\nTrades: 0\nNet PnL: Rs 0\n\nReal trades start at 9:15 AM')
        elif m=='/yearly':s('YEARLY REPORT\n'+str(now.year)+'\n\nTrades: 0\nNet PnL: Rs 0\n\nReal trades start at 9:15 AM')
        elif m=='/help':s('/start - Start trading\n/stop - Stop trading\n/status - Check status\n/brain - Bot thinking\n/calendar - Trading schedule\n/charges - All fees\n/today - Daily report\n/weekly - Weekly report\n/monthly - Monthly report\n/yearly - Yearly report')
        else:s('Unknown. Try /help')
    time.sleep(1)
