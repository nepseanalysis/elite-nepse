# Elite NEPSE V12 data quality gate
# Standard library only. Run: python scripts/v12_data_audit.py
import json, urllib.request, datetime, collections
BASE="https://samirwagle.github.io/Nepse-All-Scraper/docs/api/"
def fetch(path):
    with urllib.request.urlopen(BASE+path, timeout=30) as response:
        return json.load(response)
def audit(prices, archive):
    counts=collections.Counter()
    invalid=[]
    for symbol,row in prices.items():
        try:
            day=datetime.date.fromisoformat(row["date"]).isoformat()
            o,h,l,c=[float(row[k]) for k in ("open","high","low","ltp")]
            if not (0<l<=min(o,c)<=max(o,c)<=h):
                raise ValueError("OHLC")
            counts[day]+=1
        except (ValueError,TypeError,KeyError):
            invalid.append(symbol)
    dates=[datetime.date.fromisoformat(r["date"]).isoformat() for r in archive]
    latest=max(dates,default=None)
    price_day=counts.most_common(1)[0][0] if counts else None
    repeated=[b["date"] for a,b in zip(archive,archive[1:]) if a.get("size_bytes") and a.get("size_bytes")==b.get("size_bytes")]
    return {"price_session":price_day,"floorsheet_latest":latest,"price_date_counts":dict(counts),"invalid_symbols":invalid,"archive_dates":len(set(dates)),"duplicate_dates":len(dates)-len(set(dates)),"same_size_review":repeated,"sessions_aligned":bool(price_day and price_day==latest),"signals_ready":False,"reason":"Archive contents, official session dates and source reconciliation still require verification."}
if __name__=="__main__":
    print(json.dumps(audit(fetch("latest.json"),fetch("floorsheet/index.json")),indent=2))
