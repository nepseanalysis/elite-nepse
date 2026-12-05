import csv, io, json, math, re
from collections import defaultdict
from decimal import Decimal
from pathlib import Path
from statistics import mean, pstdev
from urllib.request import urlopen

BASE="https://raw.githubusercontent.com/binayabaral/nepal-market-data/main/data/nepse/"
def ema(x,p):
    out=[mean(x[:p])]
    for v in x[p:]: out.append(out[-1]+2*(v-out[-1])/(p+1))
    return out
def indicators(rows, cutoff):
    rows=sorted((r for r in rows if r["published_date"]<=cutoff),key=lambda r:r["published_date"])
    if len(rows)<50 or rows[-1]["published_date"]!=cutoff or len({r["published_date"] for r in rows})!=len(rows): raise ValueError("Missing or duplicate history")
    x=[float(r["close"]) for r in rows]
    if any(not math.isfinite(v) or v<=0 for v in x): raise ValueError("Invalid close")
    d=[b-a for a,b in zip(x,x[1:])]
    g=mean(max(v,0) for v in d[:14]); l=mean(max(-v,0) for v in d[:14])
    for v in d[14:]: g=(13*g+max(v,0))/14; l=(13*l+max(-v,0))/14
    rsi=100-100/(1+g/l) if l else (100 if g else 50)
    mac=[a-b for a,b in zip(ema(x,12)[14:],ema(x,26))]
    m=mean(x[-20:]); sd=pstdev(x[-20:])
    return dict(close=x[-1],rsi=rsi,sma20=m,macd=mac[-1],histogram=mac[-1]-ema(mac,9)[-1],upper=m+2*sd,lower=m-2*sd,corporate_actions_verified=False)
def evaluate(flows, t):
    p=max((Decimal(r["net_amount"]) for r in flows if r["positive_days"]==3 and r["net_quantity"]>0),default=Decimal(0))
    n=max((-Decimal(r["net_amount"]) for r in flows if r["negative_days"]==3 and r["net_quantity"]<0),default=Decimal(0))
    conflict=min(p,n)>0 and min(p,n)*2>=max(p,n)
    bias="neutral"
    if not conflict and p>2*n and 50<=t["rsi"]<70 and t["histogram"]>0 and t["sma20"]<t["close"]<=t["upper"]: bias="bullish research"
    if not conflict and n>2*p and 30<t["rsi"]<50 and t["histogram"]<0 and t["lower"]<=t["close"]<t["sma20"]: bias="bearish research"
    return dict(buyer_amount=str(p),seller_amount=str(n),conflict=conflict,research_bias=bias)
def main():
    report=json.loads(Path("broker-flow-report.json").read_text())
    groups=defaultdict(list)
    for r in report["flows"]: groups[r["symbol"]].append(r)
    out=[]; cutoff=report["sessions"][-1]
    # Pilot: nine historically identified symbols; no live recommendations.
    for s in ["LSL","PHCL","PCBL","SAHAS","GBIME","CITY","SHIVM","HURJA","SHPC"]:
        try:
            if not re.fullmatch("[A-Z0-9-]+",s): raise ValueError("Invalid symbol")
            raw=urlopen(BASE+s+".csv",timeout=45).read().decode("utf-8-sig")
            t=indicators(csv.DictReader(io.StringIO(raw)),cutoff)
            out.append(dict(symbol=s,technical=t,**evaluate(groups[s],t)))
        except Exception as e: out.append(dict(symbol=s,error=str(e)))
    Path("multi-factor-report.json").write_text(json.dumps(dict(as_of=cutoff,officially_verified=False,published_signals=[],research=out),indent=2))
if __name__=="__main__": main()
