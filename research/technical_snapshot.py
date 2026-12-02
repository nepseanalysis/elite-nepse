import csv,io,json,math
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
from multi_factor import indicators,BASE
from rolling_market import read

def snapshot(benchmark,rows,now):
    day=benchmark["rows"][-1]["date"]
    if day>now.date().isoformat() or (day==now.date().isoformat() and now.hour<16):
        raise ValueError("Unclosed session")
    history=[dict(published_date=r["date"],close=r["ltp"]) for r in benchmark["rows"]]
    result=indicators(history,day)
    stocks=[]
    for symbol,history in rows.items():
        try: stocks.append(dict(symbol=symbol,as_of=day,technical=indicators(history,day)))
        except ValueError as e: stocks.append(dict(symbol=symbol,error=str(e)))
    return dict(as_of=day,checked_at=now.isoformat(),officially_verified=False,published_signals=[],benchmark=result,stocks=stocks)

def main():
    from sync_benchmark import main as sync
    sync()
    benchmark=json.loads(Path("research/benchmark_nepse.json").read_text())
    rows={}
    for symbol in ("LSL","PHCL","PCBL","SAHAS","GBIME","CITY","SHIVM","HURJA","SHPC"):
        try: rows[symbol]=list(csv.DictReader(io.StringIO(read(BASE+symbol+".csv").decode("utf-8-sig"))))
        except Exception: rows[symbol]=[]
    out=snapshot(benchmark,rows,datetime.now(ZoneInfo("Asia/Kathmandu")))
    Path("research/technical-snapshot.json").write_text(json.dumps(out,indent=2))
if __name__=="__main__": main()
