import csv,io,json,math
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
from multi_factor import indicators,BASE,ema
from full_market import extra
from concurrent.futures import ThreadPoolExecutor
import re
from rolling_market import read

def chart_history(history,day):
    rows=sorted((r for r in history if r["published_date"]<=day),key=lambda r:r["published_date"])
    out=[]
    for r in rows:
        o,h,l,c,v=[float(r[k]) for k in ("open","high","low","close","traded_quantity")]
        if not all(math.isfinite(x) for x in (o,h,l,c,v)) or not 0<l<=min(o,c)<=max(o,c)<=h or v<0:
            out.append(dict(date=r["published_date"],close=c,invalid=True))
            continue
        out.append(dict(date=r["published_date"],open=o,high=h,low=l,close=c,volume=v))
    if not out or out[-1]["date"]!=day: raise ValueError("Chart cutoff mismatch")
    x=[r["close"] for r in out]
    for period in (20,50):
        for i,value in enumerate(ema(x,period),period-1): out[i]["ema"+str(period)]=value
    from statistics import mean,pstdev
    for i in range(19,len(out)):
        m=mean(x[i-19:i+1]); sd=pstdev(x[i-19:i+1])
        out[i].update(upper=m+2*sd,lower=m-2*sd)
    mac=[a-b for a,b in zip(ema(x,12)[14:],ema(x,26))]
    for i,value in enumerate(mac,25): out[i]["macd"]=value
    for i,value in enumerate(ema(mac,9),33): out[i].update(signal=value,histogram=out[i]["macd"]-value)
    d=[b-a for a,b in zip(x,x[1:])]
    g=mean(max(v,0) for v in d[:14]); l=mean(max(-v,0) for v in d[:14])
    for i in range(14,len(x)):
        if i>14: g=(13*g+max(d[i-1],0))/14; l=(13*l+max(-d[i-1],0))/14
        out[i]["rsi"]=100-100/(1+g/l) if l else (100 if g else 50)
    return [r for r in out[-270:] if not r.get("invalid")]

def snapshot(benchmark,rows,now):
    day=benchmark["rows"][-1]["date"]
    if day>now.date().isoformat() or (day==now.date().isoformat() and now.hour<16):
        raise ValueError("Unclosed session")
    history=[dict(published_date=r["date"],close=r["ltp"]) for r in benchmark["rows"]]
    result=indicators(history,day)
    closes=[r['ltp'] for r in benchmark['rows']]
    result.update(ema20=ema(closes,20)[-1],ema50=ema(closes,50)[-1],support=min(r['low'] for r in benchmark['rows'][-21:-1]) if 'low' in benchmark['rows'][-1] else None,resistance=max(r['high'] for r in benchmark['rows'][-21:-1]) if 'high' in benchmark['rows'][-1] else None)
    stocks=[]
    for symbol,history in rows.items():
        try:
            dates=[r["published_date"] for r in history if r["published_date"]<=day]
            if not dates: raise ValueError("No available price history")
            if len(set(dates))!=len(dates): raise ValueError("Duplicate session dates")
            if max(dates)!=day: raise ValueError("Stale price history: "+max(dates))
            if len(dates)<50: raise ValueError("Insufficient history: "+str(len(dates))+" sessions")
            stocks.append(dict(symbol=symbol,as_of=day,technical=extra(history,day)))
        except (ValueError,KeyError,TypeError) as e: stocks.append(dict(symbol=symbol,error=str(e)))
    return dict(as_of=day,checked_at=now.isoformat(),officially_verified=False,published_signals=[],benchmark=result,stocks=stocks,eligible=len(stocks),analyzed=sum('technical' in r for r in stocks),errors=sum('error' in r for r in stocks))

def main():
    from sync_benchmark import main as sync
    sync()
    benchmark=json.loads(Path("research/benchmark_nepse.json").read_text())
    ref=list(csv.DictReader(io.StringIO(read(BASE+"../reference/nepse-symbols.csv").decode("utf-8-sig"))))
    symbols=sorted({r["symbol"] for r in ref if r["instrument_type"]=="ordinary" and r["status"]=="listed" and re.fullmatch("[A-Z0-9-]+",r["symbol"])})
    if not symbols: raise ValueError("Empty eligible universe")
    def load(symbol):
        try: return symbol,list(csv.DictReader(io.StringIO(read(BASE+symbol+".csv").decode("utf-8-sig"))))
        except Exception: return symbol,[]
    with ThreadPoolExecutor(max_workers=6) as pool: rows=dict(pool.map(load,symbols))
    out=snapshot(benchmark,rows,datetime.now(ZoneInfo("Asia/Kathmandu")))
    metadata={r["symbol"]:r for r in ref}
    for stock in out["stocks"]:
        stock["sector"]=metadata.get(stock["symbol"],{}).get("sector") or "Unknown"
    folder=Path("research/charts"); folder.mkdir(exist_ok=True)
    for stock in out["stocks"]:
        if "technical" not in stock: continue
        symbol=stock["symbol"]
        try:
            bars=chart_history(rows[symbol],out["as_of"])
            last=bars[-1]
            for key in ("close","rsi","macd","histogram","ema20","ema50","upper","lower"):
                if not math.isclose(last[key],stock["technical"][key],rel_tol=1e-9,abs_tol=1e-8): raise ValueError("Indicator mismatch: "+key)
            (folder/(symbol+".json")).write_text(json.dumps(dict(symbol=symbol,as_of=out["as_of"],officially_verified=False,bars=bars),allow_nan=False))
            stock["chart_available"]=True
        except (ValueError,KeyError,TypeError) as e:
            stock["chart_error"]=str(e)
    Path("research/technical-snapshot.json").write_text(json.dumps(out,indent=2,allow_nan=False))
if __name__=="__main__": main()
