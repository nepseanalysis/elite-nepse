"""Experimental V12 scanner; no live recommendations until independently validated."""
import math
def screen(rows, flows, *, verified=False):
    if verified is not True:
        return {"status":"NO TRADE","reason":"Data verification required"}
    try:
        from datetime import date
        if len(rows)<21 or len({r["date"] for r in rows})!=len(rows):
            return {"status":"NO TRADE","reason":"Insufficient or duplicate price sessions"}
        if any(date.fromisoformat(r["date"]).isoformat()!=r["date"] for r in rows): raise ValueError()
        rows=sorted(rows,key=lambda r:r["date"])
        c=[float(r["ltp"]) for r in rows]
        v=[float(r["qty"]) for r in rows]
        if any(not math.isfinite(x) or x<=0 for x in c+v): raise ValueError()
        if flows["dates"]!=[r["date"] for r in rows[-3:]]: raise ValueError()
        brokers=flows["flows"]
        if not brokers or len({b["symbol"] for b in brokers})!=1 or len({b["broker"] for b in brokers})!=len(brokers): raise ValueError()
        if any(b["buy_qty"]<0 or b["sell_qty"]<0 or b["net_qty"]!=b["buy_qty"]-b["sell_qty"] for b in brokers): raise ValueError()
        for b in brokers:
            if any(type(b[k]) is not int for k in ("buy_qty","sell_qty","net_qty","net_buy_days","net_sell_days")): raise ValueError()
            if not (0<=b["net_buy_days"]<=3 and 0<=b["net_sell_days"]<=3 and b["net_buy_days"]+b["net_sell_days"]<=3): raise ValueError()
        total=sum(b["buy_qty"] for b in brokers)
        if total<=0 or total!=sum(b["sell_qty"] for b in brokers): raise ValueError()
        buy=sum(b["net_qty"] for b in brokers if b["net_qty"]>0 and b["net_buy_days"]>=2)/total
        sell=-sum(b["net_qty"] for b in brokers if b["net_qty"]<0 and b["net_sell_days"]>=2)/total
    except (KeyError,TypeError,ValueError,ZeroDivisionError):
        return {"status":"NO TRADE","reason":"Invalid or mismatched input"}
    ratio=v[-1]/(sum(v[-21:-1])/20)
    ma=sum(c[-20:])/20
    rally=100*(c[-1]/c[-6]-1)
    candidate="NONE"
    if ratio>=1.5 and c[-1]>ma and buy>=.15 and buy>sell and 0<rally<5:
        candidate="BUY_RESEARCH"
    elif ratio>=1.5 and c[-1]<c[-2] and sell>=.15 and sell>buy:
        candidate="SELL_RESEARCH"
    return {"status":"NO TRADE","research_candidate":candidate,"volume_ratio":ratio,"five_session_return_pct":rally,"persistent_buy_share":buy,"persistent_sell_share":sell,"reason":"Experimental thresholds; independent validation pending"}
