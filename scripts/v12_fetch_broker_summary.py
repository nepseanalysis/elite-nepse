"""Download bounded archive files and produce unverified broker summaries."""
import datetime,json,tempfile,pathlib,urllib.request,os,hashlib
from decimal import Decimal
from collections import defaultdict
from v12_broker_flow import analyze
ROOT="https://raw.githubusercontent.com/SamirWagle/Nepse-All-Scraper/main/"
INDEX=ROOT+"docs/api/floorsheet/index.json"
def download(url,limit):
    with urllib.request.urlopen(url,timeout=60) as response:
        if response.geturl()!=url: raise ValueError("Unexpected redirect")
        data=response.read(limit+1)
    if len(data)>limit: raise ValueError("Download exceeds limit")
    return data
def aggregate(daily):
    windows={}
    for n in sorted(set((1,3,5,10,20,60,120,250,len(daily)))):
        if n<=0: continue
        dates=sorted(daily)[-n:]
        if len(dates)<n: continue
        totals=defaultdict(lambda:[0,0,Decimal(0),0,0])
        for day in dates:
            for x in daily[day]:
                t=totals[x["symbol"],x["broker"]]
                t[0]+=x["buy_qty"];t[1]+=x["sell_qty"];t[2]+=Decimal(x["net_value_npr"])
                t[3]+=x["net_buy_days"];t[4]+=x["net_sell_days"]
        windows[n]={"dates":dates,"flows":[{"symbol":s,"broker":b,"buy_qty":t[0],"sell_qty":t[1],"net_qty":t[0]-t[1],"net_value_npr":str(t[2]),"net_buy_days":t[3],"net_sell_days":t[4]} for (s,b),t in sorted(totals.items())]}
    return {"windows":windows,"verified":False,"note":"Observed transaction flows, not holdings; archive completeness unverified."}
def main():
    index=json.loads(download(INDEX,2_000_000))
    if not isinstance(index,list): raise ValueError("Invalid index")
    entries={}
    for row in index:
        day=row["date"]
        if datetime.date.fromisoformat(day).isoformat()!=day or day in entries: raise ValueError("Invalid or duplicate date")
        entries[day]=row
    limit=int(os.environ.get('V12_SESSIONS','3'))
    if limit not in (3,5,10,20,60,120,250): raise ValueError('Unsupported session limit')
    previous=pathlib.Path("research/generated/broker_audit.json")
    if previous.exists():
        prior=json.loads(previous.read_text())
        prior_dates=prior.get("archive_dates",[])
        if not isinstance(prior_dates,list): raise ValueError("Invalid previous audit")
        if len(prior_dates)>limit:
            limit=len(prior_dates)
        if len(entries)<len(prior_dates): raise ValueError("Archive coverage regressed")
    dates=sorted(entries)[-limit:]
    if previous.exists() and prior_dates and dates[-1]<max(prior_dates):
        raise ValueError("Archive latest date regressed")
    if len(dates)<3: raise ValueError("Insufficient archive sessions")
    cache=pathlib.Path("research/generated/daily")
    cache.mkdir(parents=True,exist_ok=True)
    daily={}
    rejected={}
    repairs={}
    hashes=set()
    revisions={}
    with tempfile.TemporaryDirectory() as tmp:
        for day in dates:
            row=entries[day]
            url=ROOT+"data/floorsheet/floorsheet_"+day+".csv"
            if row["csv_url"]!=url: raise ValueError("Unexpected archive URL")
            saved=cache/(day+".json")
            item=json.loads(saved.read_text()) if saved.exists() else {}
            # Hash every selected archive, including same-size historical revisions.
            data=download(url,30_000_000)
            if len(data)!=row["size_bytes"]: raise ValueError("Archive size mismatch")
            digest=hashlib.sha256(data).hexdigest()
            if item.get('sha256') and item['sha256']!=digest:
                revisions[day]={'previous':item['sha256'],'current':digest}
            if item.get('sha256')!=digest or item.get('schema')!=1 or item.get('size')!=len(data):
                path=pathlib.Path(tmp)/(day+".csv")
                path.write_bytes(data)
                print("Validating floorsheet:",day,flush=True)
                try:
                    parsed=analyze([(day,path)],deduplicate=True)
                    flows=parsed["windows"][1]["flows"]
                except ValueError as exc:
                    if str(exc)!="Missing or repeated contract":
                        raise ValueError(f"Floorsheet {day}: {exc}") from exc
                    rejected[day]=str(exc)
                    print(f"Quarantined floorsheet {day}: {exc}",flush=True)
                    continue
                item={"schema":1,"duplicate_repairs":parsed["duplicate_repairs"].get(day,0),"size":len(data),"sha256":hashlib.sha256(data).hexdigest(),"flows":flows}
                saved.write_text(json.dumps(item,separators=(",",":"),allow_nan=False))
            if item["sha256"] in hashes: raise ValueError("Repeated file content")
            hashes.add(item["sha256"])
            daily[day]=item["flows"]
            if item.get("duplicate_repairs"): repairs[day]=item["duplicate_repairs"]
    # Never label a window complete if a rejected session falls inside it.
    if rejected:
        cutoff=max(rejected)
        daily={day:flows for day,flows in daily.items() if day>cutoff}
    dates=sorted(daily)
    if len(dates)<3 or (previous.exists() and len(dates)<len(prior_dates)):
        raise ValueError(f"Cannot preserve published coverage; rejected sessions: {rejected}")
    report=aggregate(daily)
    report["source"]=INDEX
    report["archive_dates"]=dates
    report["rejected_sessions"]=rejected
    report["requested_sessions"]=limit
    report["available_archive_sessions"]=len(entries)
    report["missing_windows"]=[n for n in (1,3,5,10,20,60,120,250) if n>len(dates)]
    report["generated_at"]=datetime.datetime.now(datetime.timezone.utc).isoformat()
    report["verified"]=False
    dest=pathlib.Path("research/generated/broker_summary.json")
    dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_text(json.dumps(report,separators=(",",":"),allow_nan=False))
    audit={"verified":False,"archive_dates":dates,"generated_at":report["generated_at"],"summary_bytes":dest.stat().st_size,"summary_sha256":hashlib.sha256(dest.read_bytes()).hexdigest(),"windows":{}}
    for n,w in report["windows"].items():
        balances=defaultdict(lambda:[0,Decimal(0)])
        for x in w["flows"]:
            t=balances[x["symbol"]]
            t[0]+=x["net_qty"];t[1]+=Decimal(x["net_value_npr"])
        if not balances or any(q!=0 or v!=0 for q,v in balances.values()): raise ValueError("Unbalanced broker flows")
        audit["windows"][n]={"dates":w["dates"],"symbols":len(balances),"broker_rows":len(w["flows"]),"balanced":True}
    (dest.parent/"broker_audit.json").write_text(json.dumps(audit,indent=2))
    # Publish stock-specific bundles so mobile clients need not download the full report.
    shards=dest.parent/"stocks"
    shards.mkdir(exist_ok=True)
    by_symbol=defaultdict(dict)
    unsupported_symbols=set()
    for n,w in report["windows"].items():
        grouped=defaultdict(list)
        for x in w["flows"]:
            grouped[x["symbol"]].append(x)
        for symbol,flows in grouped.items():
            if not __import__("re").fullmatch(r"[A-Z0-9_-]{1,24}(?:/[A-Z0-9_-]{1,24})?",symbol):
                unsupported_symbols.add(symbol)
                continue
            by_symbol[symbol][n]={"dates":w["dates"],"flows":flows}
    for symbol,windows in by_symbol.items():
        # Empty windows are valid for stocks with no transactions in that period.
        for n,w in report["windows"].items():
            windows.setdefault(n,{"dates":w["dates"],"flows":[]})
        (shards/(symbol.replace("/","~")+".json")).write_text(json.dumps({"verified":False,"generated_at":report["generated_at"],"windows":windows},separators=(",",":"),allow_nan=False))
    audit["archive_revisions"]=revisions
    audit["duplicate_repairs"]=repairs
    audit["rejected_sessions"]=rejected
    audit["requested_sessions"]=limit
    audit["stock_bundles"]={"published":len(by_symbol),"unsupported_symbols":sorted(unsupported_symbols)}
    (dest.parent/"broker_audit.json").write_text(json.dumps(audit,indent=2))
    print("Stock bundles:",len(by_symbol),"Unsupported symbols:",repr(sorted(unsupported_symbols)))
    for old in shards.glob("*.json"):
        if old.stem.replace("~","/") not in by_symbol: old.unlink()


if __name__=="__main__": main()
