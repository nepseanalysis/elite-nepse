import csv,io,json,math
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
from multi_factor import indicators,BASE,ema
from full_market import extra
from concurrent.futures import ThreadPoolExecutor
import re
from rolling_market import read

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
    Path("research/technical-snapshot.json").write_text(json.dumps(out,indent=2,allow_nan=False))
if __name__=="__main__": main()
