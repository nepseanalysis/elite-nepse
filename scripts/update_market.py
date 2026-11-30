import json, os, math, urllib.request, urllib.parse, pathlib, datetime
url="https://www.nepalstock.com.np/api/nots/nepse-data/today-price"
payload=json.loads(os.environ.get("NEPSE_REQUEST_JSON") or '{"id":1509509}')
rows=[]
for page in range(100):
    req=urllib.request.Request(url+"?"+urllib.parse.urlencode({"page":page,"size":20}),data=json.dumps(payload).encode(),headers={"Content-Type":"application/json","Accept":"application/json"},method="POST")
    with urllib.request.urlopen(req,timeout=30) as r:
        obj=json.load(r)
    if obj.get("number")!=page or not isinstance(obj.get("content"),list):
        raise ValueError("Unexpected pagination")
    rows.extend(obj["content"])
    if obj.get("last"):
        if len(rows)!=obj.get("totalElements"): raise ValueError("Incomplete snapshot")
        break
else:
    raise ValueError("Pagination limit")
if not rows: raise ValueError("Empty snapshot")
path=pathlib.Path("data/market.json")
data=json.loads(path.read_text()) if path.exists() else {"source":"NEPSE","instruments":{}}
seen=set()
for row in rows:
    symbol=row["symbol"]
    date=datetime.date.fromisoformat(row["businessDate"]).isoformat()
    close=float(row["closePrice"])
    if not isinstance(symbol,str) or not symbol or not math.isfinite(close) or close<=0 or (symbol,date) in seen: raise ValueError("Invalid or duplicate row")
    seen.add((symbol,date))
    history={x["date"]:x for x in data["instruments"].get(symbol,[])}
    history[date]={"date":date,"close":close}
    data["instruments"][symbol]=sorted(history.values(),key=lambda x:x["date"])
data["source"]="NEPSE"
data["updated_at"]=datetime.datetime.now(datetime.timezone.utc).isoformat()
path.parent.mkdir(exist_ok=True)
path.write_text(json.dumps(data,separators=(",",":")))
