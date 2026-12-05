"""Build point-in-time research candidates from daily broker caches and price history."""
from v12_fetch_broker_summary import aggregate
from v12_signal_fusion import evaluate
from v12_event_backtest import backtest

def study(symbol,prices,daily,benchmark):
    prices=sorted(prices,key=lambda r:r["date"])
    benchmark=sorted(benchmark,key=lambda r:r["date"])
    dates=[r["date"] for r in prices]
    if len(set(dates))!=len(dates): raise ValueError("Duplicate price dates")
    archive=sorted(daily)
    candidates={}
    eligible=0
    for i in range(34,len(prices)):
        day=dates[i]
        if day not in daily: continue
        past=[d for d in archive if d<=day][-3:]
        if past!=dates[i-2:i+1]: continue
        # Aggregate only this instrument and only sessions known at signal close.
        subset={d:[r for r in daily[d] if r["symbol"]==symbol] for d in past}
        window=aggregate(subset)["windows"][3]
        if not window["flows"]: continue
        bench=[r for r in benchmark if r["date"]<=day]
        if not bench or bench[-1]["date"]!=day: continue
        result=evaluate(prices[:i+1],window,bench)
        if result["market_regime"]["regime"]=="UNKNOWN" or result["technical"] is None: continue
        eligible+=1
        candidates[day]=result["research_candidate"]
    return {"symbol":symbol,"verified":False,"eligible_sessions":eligible,"candidate_counts":{k:list(candidates.values()).count(k) for k in ("BUY_RESEARCH","SELL_RESEARCH","NONE")},"targets":{str(t):backtest(prices,candidates,target=t/100) for t in (2,3,5,7,10)},"note":"Archive research only; benchmark and price coverage must be independently reconciled."}
