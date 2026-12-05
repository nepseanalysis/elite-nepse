"""Descriptive broker pressure, not holdings or executable trading signals."""
from collections import defaultdict

def pressure(window):
    dates=window["dates"]
    n=len(dates)
    if n<1 or len(set(dates))!=n: raise ValueError("Invalid dates")
    groups=defaultdict(list)
    seen=set()
    for r in window["flows"]:
        key=(r["symbol"],r["broker"])
        b,s,d,e=(r[k] for k in ("buy_qty","sell_qty","net_buy_days","net_sell_days"))
        if key in seen or any(type(x) is not int or x<0 for x in (b,s,d,e)) or d+e>n or r["net_qty"]!=b-s:
            raise ValueError("Invalid broker row")
        seen.add(key)
        groups[key[0]].append(r)
    out=[]
    for symbol,rows in sorted(groups.items()):
        volume=sum(r["buy_qty"] for r in rows)
        if volume!=sum(r["sell_qty"] for r in rows): raise ValueError("Unbalanced volume")
        if not volume: continue
        minimum=(2*n+2)//3
        buyers=sorted((r for r in rows if r["net_qty"]>0 and r["net_buy_days"]>=minimum),key=lambda r:-r["net_qty"])
        sellers=sorted((r for r in rows if r["net_qty"]<0 and r["net_sell_days"]>=minimum),key=lambda r:r["net_qty"])
        buy=sum(r["net_qty"] for r in buyers)/volume
        sell=-sum(r["net_qty"] for r in sellers)/volume
        out.append({"symbol":symbol,"sessions":n,"volume":volume,"persistent_buy_share":buy,"persistent_sell_share":sell,"pressure_difference":buy-sell,"top_buyers":[{"broker":r["broker"],"net_qty":r["net_qty"]} for r in buyers[:5]],"top_sellers":[{"broker":r["broker"],"net_qty":r["net_qty"]} for r in sellers[:5]],"status":"NO TRADE"})
    return {"verified":False,"results":out,"note":"Descriptive net transaction pressure; not holdings or a validated strategy."}
