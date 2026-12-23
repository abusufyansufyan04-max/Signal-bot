import os, requests

TOKEN = os.environ["BOT_TOKEN"]
CHAT = os.environ["CHAT_ID"]
COINS = ["BTCUSDT","ETHUSDT","SOLUSDT","XRPUSDT","DOGEUSDT","BNBUSDT"]
TF, HTF, RR = "1H", "4H", 1.5
FEE, SLIP, MAXB = 0.0006, 0.0002, 48

def candles(sym, tf, lim=1000):
    r = requests.get("https://api.bitget.com/api/v2/mix/market/candles",
        params={"symbol":sym,"productType":"USDT-FUTURES","granularity":tf,"limit":lim}, timeout=20)
    d = r.json()["data"]
    return sorted([{"t":int(c[0]),"o":float(c[1]),"h":float(c[2]),"l":float(c[3]),"c":float(c[4]),"v":float(c[5])} for c in d], key=lambda x:x["t"])

def ema(a,n):
    k=2/(n+1); o=[None]*len(a)
    if len(a)<n: return o
    e=sum(a[:n])/n; o[n-1]=e
    for i in range(n,len(a)): e=a[i]*k+e*(1-k); o[i]=e
    return o

def rma(a,n):
    o=[None]*len(a); f=next((i for i,x in enumerate(a) if x is not None),None)
    if f is None or len(a)-f<n: return o
    o[f+n-1]=sum(a[f:f+n])/n
    for i in range(f+n,len(a)): o[i]=(o[i-1]*(n-1)+a[i])/n
    return o

def indicators(cs):
    n=len(cs); c=[x["c"] for x in cs]
    tr=[None]; pd=[None]; md=[None]
    for i in range(1,n):
        h,l,pc=cs[i]["h"],cs[i]["l"],cs[i-1]["c"]
        up=h-cs[i-1]["h"]; dn=cs[i-1]["l"]-l
        tr.append(max(h-l,abs(h-pc),abs(l-pc)))
        pd.append(up if up>dn and up>0 else 0)
        md.append(dn if dn>up and dn>0 else 0)
    atr=rma(tr,14); sp=rma(pd,14); sm=rma(md,14)
    dx=[None if atr[i] is None or sp[i] is None else (100*abs(100*sp[i]/atr[i]-100*sm[i]/atr[i])/(100*sp[i]/atr[i]+100*sm[i]/atr[i]) if sp[i]+sm[i] else 0) for i in range(n)]
    g=[None]; ls=[None]
    for i in range(1,n):
        d=c[i]-c[i-1]; g.append(d if d>0 else 0); ls.append(-d if d<0 else 0)
    ag=rma(g,14); al=rma(ls,14)
    rsi=[None if ag[i] is None else (100 if al[i]==0 else 100-100/(1+ag[i]/al[i])) for i in range(n)]
    vm=[None]*n
    for i in range(19,n): vm[i]=sum(cs[j]["v"] for j in range(i-19,i+1))/20
    return {"e20":ema(c,20),"e50":ema(c,50),"e200":ema(c,200),"atr":atr,"adx":rma(dx,14),"rsi":rsi,"vm":vm}

def sig(cs,I,i):
    x=cs[i]
    if i<210 or I["e200"][i] is None or I["adx"][i] is None or I["rsi"][i] is None or I["vm"][i] is None: return None
    if I["adx"][i]<20 or x["v"]<I["vm"][i]*0.7: return None
    tl=any(cs[j]["l"]<=I["e20"][j]+0.3*I["atr"][j] for j in range(i-4,i+1))
    ts=any(cs[j]["h"]>=I["e20"][j]-0.3*I["atr"][j] for j in range(i-4,i+1))
    if x["c"]>I["e50"][i] and I["e50"][i]>I["e200"][i] and I["e20"][i]>I["e50"][i] and tl and x["c"]>I["e20"][i] and x["c"]>x["o"] and 45<I["rsi"][i]<65: return "L"
    if x["c"]<I["e50"][i] and I["e50"][i]<I["e200"][i] and I["e20"][i]<I["e50"][i] and ts and x["c"]<I["e20"][i] and x["c"]<x["o"] and 35<I["rsi"][i]<55: return "S"
    return None

def plan(cs,I,i,s,en):
    a=I["atr"][i]; w=cs[i-4:i+1]
    sl=min(en-1.5*a, min(c["l"] for c in w)-0.2*a) if s=="L" else max(en+1.5*a, max(c["h"] for c in w)+0.2*a)
    d=abs(en-sl)
    return sl, (en+RR*d if s=="L" else en-RR*d), d

def backtest(cs,I):
    T=[]; busy=-1
    for i in range(210,len(cs)-2):
        if i<=busy: continue
        s=sig(cs,I,i)
        if not s: continue
        en=cs[i+1]["o"]*(1+SLIP if s=="L" else 1-SLIP)
        sl,tp,d=plan(cs,I,i,s,en)
        if d<=0: continue
        raw=None; end=i+1
        for j in range(i+1,min(len(cs),i+1+MAXB)):
            end=j; c=cs[j]
            if (c["l"]<=sl if s=="L" else c["h"]>=sl): raw=-1; break
            if (c["h"]>=tp if s=="L" else c["l"]<=tp): raw=RR; break
        if raw is None:
            xp=cs[end]["c"]; raw=((xp-en) if s=="L" else (en-xp))/d
        T.append(raw-en*(2*FEE+SLIP)/d); busy=end
    return T

def record_ok(T):
    if len(T)<10: return False
    gp=sum(r for r in T if r>0); gl=-sum(r for r in T if r<=0)
    pf=gp/gl if gl else 99
    oos=T[int(len(T)*0.6):]
    return sum(T)/len(T)>0.05 and pf>1.2 and (len(oos)<5 or sum(oos)>0)

def htf_trend(sym):
    try:
        cs=candles(sym,HTF,300); I=indicators(cs); k=len(cs)-2
        if I["e200"][k] is None: return None
        if cs[k]["c"]>I["e50"][k] and I["e50"][k]>I["e200"][k]: return 1
        if cs[k]["c"]<I["e50"][k] and I["e50"][k]<I["e200"][k]: return -1
        return 0
    except Exception:
        return None

def send(text):
    requests.post(f"https://api.telegram.org/bot{TOKEN}/sendMessage",
        data={"chat_id":CHAT,"text":text}, timeout=20)

for sym in COINS:
    try:
        cs=candles(sym,TF); I=indicators(cs); T=backtest(cs,I)
        k=len(cs)-2; s=sig(cs,I,k); px=cs[-1]["c"]
        print(sym, "signal:", s, "| trades:", len(T), "| record_ok:", record_ok(T), "| ADX:", round(I["adx"][k],1), "| RSI:", round(I["rsi"][k],1))
        if not s or not record_ok(T): continue
        if abs(px-cs[k]["c"])>=0.5*I["atr"][k]: continue
        h=htf_trend(sym)
        if h is not None and ((s=="L" and h<0) or (s=="S" and h>0)): continue
        sl,tp,d=plan(cs,I,k,s,px)
        wins=sum(1 for r in T if r>0)
        send(f"{'🟢 LONG' if s=='L' else '🔴 SHORT'} {sym} {TF}\n"
             f"Entry: {px}\nSL: {sl:.5g}\nTP: {tp:.5g} (1:1.5)\n"
             f"Record: pichle {len(T)} trades mein {wins} jeete (ACHA)\n"
             f"Tool wali saari shartein poori hain.")
    except Exception as e:
        print(sym, e)
print("check ho gaya")
