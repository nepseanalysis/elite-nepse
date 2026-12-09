"""Technical features calculated using only completed historical sessions."""
import math
from datetime import date
def indicators(rows):
    try:
        rows=sorted(rows,key=lambda r:r["date"])
        dates=[date.fromisoformat(r["date"]) for r in rows]
        c=[float(r["ltp"]) for r in rows]
        if len(c)<35 or len(set(dates))!=len(c) or any(not math.isfinite(x) or x<=0 for x in c): return None
    except (KeyError,TypeError,ValueError,OverflowError): return None
    def ema(a,n):
        out=[sum(a[:n])/n]
        for x in a[n:]: out.append(out[-1]+2/(n+1)*(x-out[-1]))
        return out
    delta=[b-a for a,b in zip(c,c[1:])]
    gain=sum(max(x,0) for x in delta[:14])/14
    loss=sum(max(-x,0) for x in delta[:14])/14
    for x in delta[14:]:
        gain=(13*gain+max(x,0))/14
        loss=(13*loss+max(-x,0))/14
    rsi=100-100/(1+gain/loss) if loss else (100 if gain else 50)
    fast,slow=ema(c,12),ema(c,26)
    macd=[a-b for a,b in zip(fast[14:],slow)]
    signal=ema(macd,9)[-1]
    ma=sum(c[-20:])/20
    sd=math.sqrt(sum((x-ma)**2 for x in c[-20:])/20)
    return {"rsi14":rsi,"macd":macd[-1],"macd_signal":signal,"macd_histogram":macd[-1]-signal,"sma20":ma,"bollinger_upper":ma+2*sd,"bollinger_lower":ma-2*sd,"close":c[-1]}
