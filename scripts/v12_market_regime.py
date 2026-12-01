"""Experimental market regime classifier. Requires verified benchmark closes."""
import math
def classify(rows):
    if len(rows)<60:
        return {"regime":"UNKNOWN","reason":"Need at least 60 verified sessions"}
    try:
        from datetime import date
        if any(date.fromisoformat(r["date"]).isoformat()!=r["date"] for r in rows): raise ValueError()
        rows=sorted(rows,key=lambda r:r["date"])
        if len({r["date"] for r in rows})!=len(rows):
            return {"regime":"UNKNOWN","reason":"Duplicate sessions"}
        c=[float(r["ltp"]) for r in rows]
        if any(not math.isfinite(x) or x<=0 for x in c): raise ValueError()
    except (ValueError,TypeError,KeyError):
        return {"regime":"UNKNOWN","reason":"Invalid closes"}
    ma20=sum(c[-20:])/20
    ma50=sum(c[-50:])/50
    prior20=sum(c[-25:-5])/20
    slope=100*(ma20/prior20-1)
    regime="BULLISH" if c[-1]>ma20>ma50 and slope>0.5 else "BEARISH" if c[-1]<ma20<ma50 and slope<-.5 else "SIDEWAYS_OR_MIXED"
    return {"regime":regime,"date":rows[-1]["date"],"ma20":ma20,"ma50":ma50,"slope_pct":slope,"experimental":True}
if __name__=="__main__":
    import json,sys
    with open(sys.argv[1]) as f: data=json.load(f)
    print(json.dumps(classify(data["data"] if isinstance(data,dict) else data),indent=2))
