import csv, io, json, math, datetime as dt
from pathlib import Path
from urllib.request import urlopen
from urllib.error import URLError
from zoneinfo import ZoneInfo
from decimal import Decimal

PATH = Path("research/benchmark_nepse.json")
URLS = [
 "https://raw.githubusercontent.com/binayabaral/nepal-market-data/main/data/nepse/NEPSE_INDEX.csv",
 "https://raw.githubusercontent.com/SauravBhattarai19/trial_nepse/main/data/nepse-index.csv",
 "https://raw.githubusercontent.com/srijankarki07/nepse-data/main/data/indices/nepse.csv",
]

def parse(raw, cutoff, historical_through=None, protected_dates=(), date_field="published_date", turnover_field=None):
    result = {}
    for row in csv.DictReader(io.StringIO(raw)):
        day = dt.date.fromisoformat(row[date_field])
        if day > cutoff or day < dt.date(2025,1,1):
            continue
        o,h,l,c = (float(row[k]) for k in ("open","high","low","close"))
        if not all(math.isfinite(v) and v > 0 for v in (o,h,l,c)) or not l <= min(o,c) <= max(o,c) <= h:
            if historical_through and day <= historical_through and day.isoformat() not in protected_dates:
                print(f"Excluded invalid historical record: {day}")
                continue
            raise ValueError(f"Invalid OHLC: {day}")
        key = day.isoformat()
        value = dict(date=key,open=o,high=h,low=l,ltp=c)
        if turnover_field and (not historical_through or day > historical_through):
            amount = Decimal(row[turnover_field])
            if not amount.is_finite() or amount <= 0:
                raise ValueError(f"Invalid turnover: {day}")
            value["turnover"] = amount
        if key in result and result[key] != value:
            raise ValueError(f"Conflicting duplicate: {key}")
        result[key] = value
    return result

def merge(old, *feeds):
    rows = {r["date"]:r for r in old["rows"]}
    latest = max(rows)
    for day in sorted(set().union(*(f.keys() for f in feeds))):
        candidates = [f[day] for f in feeds if day in f]
        if len(candidates) < 2:
            continue
        prices = [{k:v for k,v in r.items() if k != "turnover"} for r in candidates]
        amounts = {r["turnover"] for r in candidates if "turnover" in r}
        if any(p != prices[0] for p in prices) or len(amounts) > 1:
            if day > latest:
                raise ValueError(f"New source disagreement: {day}")
            continue
        if day in rows and rows[day] != prices[0]:
            raise ValueError(f"Historical revision requires review: {day}")
        if day > latest:
            rows[day] = prices[0]
    if len(rows) == len(old["rows"]):
        return old
    return dict(old, verified=False, matched_rows=len(rows), rows=[rows[k] for k in sorted(rows)])

def load_feeds(old, cutoff, opener=urlopen):
    feeds = []
    for i, url in enumerate(URLS):
        try:
            with opener(url, timeout=45) as response:
                raw = response.read().decode("utf-8-sig")
        except (URLError, TimeoutError, ConnectionError) as exc:
            print(f"Provider unavailable: {url}: {exc}")
            continue
        # Invalid data is not an outage: fail closed on schema or validation errors.
        feed = parse(raw, cutoff,
                     dt.date.fromisoformat(old["rows"][-1]["date"]),
                     {r["date"] for r in old["rows"]},
                     "date" if i == 2 else "published_date",
                     "traded_amount" if i == 0 else "turnover")
        if feed:
            feeds.append(feed)
        else:
            print(f"Provider returned no eligible rows: {url}")
    if len(feeds) < 2:
        raise ValueError("Insufficient benchmark providers; existing file preserved")
    return feeds

def main():
    now = dt.datetime.now(ZoneInfo("Asia/Kathmandu"))
    cutoff = now.date() if now.hour >= 16 else now.date()-dt.timedelta(days=1)
    old = json.loads(PATH.read_text())
    feeds = load_feeds(old, cutoff)
    new = merge(old, *feeds)
    if new != old:
        tmp = PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(new, indent=2)+"\n")
        tmp.replace(PATH)
    print(f"Rows: {len(new['rows'])}; latest: {new['rows'][-1]['date']}; official verification: false")

if __name__ == "__main__":
    main()
