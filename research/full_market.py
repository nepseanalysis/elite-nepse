import csv, io, json, math
from concurrent.futures import ThreadPoolExecutor
from collections import defaultdict
from pathlib import Path
from statistics import mean
from urllib.request import urlopen
from multi_factor import indicators, ema, evaluate, BASE

def extra(rows, cutoff):
    rows=sorted((r for r in rows if r["published_date"]<=cutoff),key=lambda r:r["published_date"])
    t=indicators(rows,cutoff)
    recent=rows[-51:]
    for r in recent:
        o,h,l,c,v=[float(r[k]) for k in ("open","high","low","close","traded_quantity")]
        if not all(math.isfinite(z) for z in (o,h,l,c,v)) or l<=0 or l>min(o,c) or h<max(o,c) or v<0: raise ValueError("Invalid OHLCV")
    x=[float(r["close"]) for r in rows]
    v=[float(r["traded_quantity"]) for r in rows[-21:]]
    if mean(v[:-1])<=0: raise ValueError("No volume baseline")
    t.update(ema20=ema(x,20)[-1],ema50=ema(x,50)[-1],relative_volume=v[-1]/mean(v[:-1]),support=min(float(r["low"]) for r in rows[-21:-1]),resistance=max(float(r["high"]) for r in rows[-21:-1]))
    return t

def rank(flow,t):
    bias=flow["research_bias"]
    direction=1 if bias=="bullish research" else -1 if bias=="bearish research" else 0
    checks=dict(broker_technical_alignment=bool(direction),ema_alignment=bool(direction and direction*(t["ema20"]-t["ema50"])>0),volume_confirmation=t["relative_volume"]>=1.2,price_level_confirmation=bool(direction and (t["close"]>t["resistance"] if direction>0 else t["close"]<t["support"])))
    score=sum(w for k,w in zip(checks,(40,25,20,15)) if checks[k]) if direction and not flow["conflict"] else 0
    risks=["unofficial data","corporate actions unverified"]
    if not checks["volume_confirmation"]: risks.append("weak relative volume")
    if flow["conflict"]: risks.append("conflicting broker flows")
    return dict(score=score,checks=checks,risks=risks)

def download(url):
    with urlopen(url,timeout=45) as f: return f.read().decode("utf-8-sig")
def main():
    report=json.loads(Path("broker-flow-report.json").read_text())
    groups=defaultdict(list)
    for r in report["flows"]: groups[r["symbol"]].append(r)
    ref={r["symbol"]:r for r in csv.DictReader(io.StringIO(download(BASE+"../reference/nepse-symbols.csv")))}
    cutoff=report["sessions"][-1]
    def scan(s):
        meta=ref.get(s.replace("/","-"),{})
        if meta.get("instrument_type")!="ordinary" or meta.get("status")!="listed": return dict(symbol=s,excluded="not classified as listed ordinary equity")
        try:
            rows=list(csv.DictReader(io.StringIO(download(BASE+s.replace("/","-")+".csv"))))
            t=extra(rows,cutoff)
            f=evaluate(groups[s],t)
            return dict(symbol=s,technical=t,**f,**rank(f,t))
        except Exception as e: return dict(symbol=s,error=str(e))
    with ThreadPoolExecutor(max_workers=6) as pool: results=list(pool.map(scan,sorted(groups)))
    results.sort(key=lambda r:(-r.get("score",-1),r["symbol"]))
    Path("full-market-report.json").write_text(json.dumps(dict(as_of=cutoff,universe=len(groups),analyzed=sum("technical" in r for r in results),excluded=sum("excluded" in r for r in results),errors=sum("error" in r for r in results),officially_verified=False,published_signals=[],research=results),indent=2,allow_nan=False))
if __name__=="__main__": main()
