import json, os, math, urllib.request, urllib.parse, urllib.error, pathlib, datetime, time, http.client
from zoneinfo import ZoneInfo

def fetch_page(req):
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req,timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as exc:
            if exc.code not in (408,429,500,502,503,504) or attempt==2: raise
        except (urllib.error.URLError,TimeoutError,http.client.RemoteDisconnected) as exc:
            if attempt==2: raise
        time.sleep(2**attempt*2)

def main():
    url="https://www.nepalstock.com.np/api/nots/nepse-data/today-price"
    payload=json.loads(os.environ.get("NEPSE_REQUEST_JSON") or '{"id":1509509}')
    rows=[]
    for page in range(100):
        req=urllib.request.Request(url+"?"+urllib.parse.urlencode({"page":page,"size":20}),data=json.dumps(payload).encode(),headers={"Content-Type":"application/json","Accept":"application/json"},method="POST")
        obj=fetch_page(req)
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
    incoming={datetime.date.fromisoformat(row["businessDate"]) for row in rows}
    if len(incoming)!=1: raise ValueError("Mixed snapshot dates")
    day=next(iter(incoming))
    now=datetime.datetime.now(ZoneInfo("Asia/Kathmandu"))
    if day>now.date() or (day==now.date() and now.hour<15): raise ValueError("Future or unclosed snapshot")
    prior=max((datetime.date.fromisoformat(x["date"]) for history in data["instruments"].values() for x in history),default=datetime.date.min)
    if day<prior: raise ValueError("Snapshot date regressed")
    if (now.date()-day).days>4: raise ValueError("Stale snapshot")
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
    data["as_of"]=day.isoformat()
    data["updated_at"]=datetime.datetime.now(datetime.timezone.utc).isoformat()
    path.parent.mkdir(exist_ok=True)
    temp=path.with_suffix(".tmp")
    temp.write_text(json.dumps(data,separators=(",",":"),allow_nan=False))
    temp.replace(path)

def run():
    try:
        main()
    except (urllib.error.URLError, TimeoutError, http.client.RemoteDisconnected) as exc:
        path=pathlib.Path("data/market.json")
        if not path.exists():
            raise
        cached=json.loads(path.read_text())
        if not isinstance(cached.get("instruments"),dict) or not cached["instruments"]:
            raise ValueError("No usable cached market data") from exc
        print("::warning::Market provider unavailable; preserving existing snapshot: "+type(exc).__name__)
        return False
    return True

if __name__=="__main__": run()

