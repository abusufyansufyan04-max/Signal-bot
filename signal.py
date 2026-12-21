import os, requests, time

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN") or os.environ.get("BOT_TOKEN")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID") or os.environ.get("CHAT_ID")

# ===== SELECTION: True = ON, False = OFF =====
COINS = {
    "BTCUSDT": True, "ETHUSDT": True, "SOLUSDT": True,
    "XRPUSDT": True, "DOGEUSDT": True, "BNBUSDT": True,
    "ADAUSDT": False, "LINKUSDT": False, "AVAXUSDT": False,
    "DOTUSDT": False, "LTCUSDT": False, "TRXUSDT": False,
    "NEARUSDT": False, "UNIUSDT": False, "ATOMUSDT": False,
}
TIMEFRAMES = {"5min": False, "15min": True, "1h": True, "4h": False}
# =============================================

DUR = {"5min": 5*60*1000, "15min": 15*60*1000, "1h": 60*60*1000, "4h": 4*60*60*1000}

def ema(vals, p):
    k = 2/(p+1); e = vals[0]
    for v in vals[1:]: e = v*k + e*(1-k)
    return e

def rsi(vals, p=14):
    gains = losses = 0
    for i in range(-p, 0):
        d = vals[i] - vals[i-1]
        gains += max(d, 0); losses += max(-d, 0)
    if losses == 0: return 100
    return 100 - 100/(1 + (gains/p)/(losses/p))

def atr(c, p=14):
    trs = []
    for i in range(1, len(c)):
        trs.append(max(c[i][2]-c[i][3], abs(c[i][2]-c[i-1][4]), abs(c[i][3]-c[i-1][4])))
    return sum(trs[-p:])/p

def adx(c, p=14):
    plus = minus = trs = 0
    for i in range(len(c)-p, len(c)):
        up = c[i][2]-c[i-1][2]; down = c[i-1][3]-c[i][3]
        plus += up if up > down and up > 0 else 0
        minus += down if down > up and down > 0 else 0
        trs += max(c[i][2]-c[i][3], abs(c[i][2]-c[i-1][4]), abs(c[i][3]-c[i-1][4]))
    if trs == 0 or plus+minus == 0: return 0
    return abs(plus-minus)/(plus+minus)*100

def send(msg):
    requests.post(f"https://api.telegram.org/bot{TOKEN}/sendMessage",
                  data={"chat_id": CHAT_ID, "text": msg}, timeout=20)

for coin, on in COINS.items():
    if not on: continue
    for tf, tf_on in TIMEFRAMES.items():
        if not tf_on: continue
        try:
            r = requests.get("https://api.bitget.com/api/v2/spot/market/candles",
                params={"symbol": coin, "granularity": tf, "limit": 100}, timeout=20)
            data = r.json()["data"]
            c = sorted([[int(x[0]), float(x[1]), float(x[2]), float(x[3]), float(x[4]), float(x[5])] for x in data])
            now_ms = int(time.time()*1000)
            c = [x for x in c if x[0] + DUR[tf] <= now_ms]
            if now_ms - (c[-1][0] + DUR[tf]) > 6*60*1000: continue
            closes = [x[4] for x in c]; vols = [x[5] for x in c]
            price = closes[-1]
            e20, e50 = ema(closes, 20), ema(closes, 50)
            r14, a14, at = rsi(closes), adx(c), atr(c)
            vol_ok = vols[-1] > sum(vols[-21:-1])/20
            side = None
            if e20 > e50 and price > e20 and 50 < r14 < 70 and a14 > 20 and vol_ok: side = "LONG 🟢"
            if e20 < e50 and price < e20 and 30 < r14 < 50 and a14 > 20 and vol_ok: side = "SHORT 🔴"
            if side:
                if "LONG" in side: tp, sl = price + 2*at, price - at
                else: tp, sl = price - 2*at, price + at
                send(f"{side} {coin} ({tf})\nEntry: {price}\nTP: {tp:.4f}\nSL: {sl:.4f}\nRSI: {r14:.1f} | ADX: {a14:.1f}")
                print("Signal:", coin, tf, side)
            else:
                print("No signal:", coin, tf)
        except Exception as e:
            print("Error:", coin, tf, e)
