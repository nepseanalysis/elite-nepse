"""Single-instrument event backtest, using dated research candidates and next-open entries."""
import math
from datetime import date
def backtest(rows,candidates,*,target=.05,stop=.03,fee=.005,max_sessions=5):
    if not (0<target<1 and 0<stop<1 and 0<=fee<1 and type(max_sessions) is int and max_sessions>0): raise ValueError("Invalid assumptions")
    rows=sorted(rows,key=lambda r:r["date"])
    dates=[date.fromisoformat(r["date"]) for r in rows]
    if len(set(dates))!=len(dates): raise ValueError("Duplicate price sessions")
    bars=[]
    for r in rows:
        o,h,l,c=(float(r[k]) for k in ("open","high","low","ltp"))
        if not all(math.isfinite(x) and x>0 for x in (o,h,l,c)) or not l<=min(o,c)<=max(o,c)<=h: raise ValueError("Invalid OHLC")
        bars.append((o,h,l,c))
    trades=[]; equity=peak=1.; drawdown=0.; i=0
    while i+max_sessions<len(rows):
        if candidates.get(rows[i]["date"])!="BUY_RESEARCH": i+=1;continue
        entry=bars[i+1][0]; floor=entry*(1-stop); ceiling=entry*(1+target)
        for j in range(i+1,i+max_sessions+1):
            o,h,l,c=bars[j]
            if o<=floor: exit_price=o;reason="gap_stop";break
            if l<=floor: exit_price=floor;reason="stop";break
            if h>=ceiling: exit_price=ceiling;reason="target";break
            exit_price=c;reason="time"
        ret=exit_price*(1-fee)/(entry*(1+fee))-1
        equity*=1+ret;peak=max(peak,equity);drawdown=max(drawdown,1-equity/peak)
        trades.append({"signal_date":rows[i]["date"],"entry_date":rows[i+1]["date"],"exit_date":rows[j]["date"],"return":ret,"reason":reason})
        i=j
    n=len(trades)
    return {"verified":False,"trades":trades,"count":n,"win_rate":sum(t["return"]>0 for t in trades)/n if n else None,"mean_return":sum(t["return"] for t in trades)/n if n else None,"compounded_return":equity-1 if n else None,"closed_trade_drawdown":drawdown if n else None,"note":"Research only; candidates must be generated point-in-time. Excludes tax, slippage and intratrade drawdown."}
