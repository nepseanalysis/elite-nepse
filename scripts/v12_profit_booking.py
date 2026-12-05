def study(rows, target, horizon=5):
    """Nonoverlapping close-to-close threshold events; no execution claims."""
    rows=sorted(rows,key=lambda r:r["date"])
    closes=[float(r["ltp"]) for r in rows]
    if any(not (0<x<float("inf")) for x in closes):
        raise ValueError("Invalid closing price")
    if len({r["date"] for r in rows})!=len(rows):
        raise ValueError("Duplicate dates")
    i=0
    events=[]
    while i+horizon<len(rows):
        base=closes[i]
        hit=next((j for j in range(i+1,min(i+6,len(rows)-horizon)) if closes[j]>=base*(1+target/100)),None)
        if hit is None:
            i+=1
            continue
        future=closes[hit+1:hit+horizon+1]
        events.append({"date":rows[hit]["date"],"forward_return":100*(future[-1]/closes[hit]-1),"drawdown":100*(min(future)/closes[hit]-1)})
        i=hit+horizon+1
    return {"target_pct":target,"events":len(events),"negative_after":sum(e["forward_return"]<0 for e in events),"events_detail":events}
if __name__=="__main__":
    import json,sys
    with open(sys.argv[1]) as f:
        data=json.load(f)
    rows=data["data"] if isinstance(data,dict) else data
    rows=[r for r in rows if sys.argv[2]<=r["date"]<=sys.argv[3]]
    print(json.dumps([study(rows,t) for t in (2,3,5,7,10)],indent=2))
