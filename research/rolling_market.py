import csv, io, json, hashlib
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from pathlib import Path
from decimal import Decimal
from urllib.request import urlopen
from audit_floorsheet import BASE
from multi_factor import BASE as PRICE
from broker_intelligence import aggregate

def select_sessions(rows, now):
    today=now.date().isoformat()
    days=sorted({r["published_date"] for r in rows if r["published_date"]<today or (r["published_date"]==today and now.hour>=16) if float(r["close"])>0})
    if len(days)<3 or (now.date()-datetime.fromisoformat(days[-1]).date()).days>4:
        raise ValueError("Missing or stale benchmark")
    return days[-3:]

def read(url):
    with urlopen(url,timeout=120) as f: return f.read()

def audit(raw,day,size,seen):
    if len(raw)!=size: raise ValueError("Archive size mismatch "+day)
    data=raw.decode("utf-8-sig")
    count=qty=0; amount=Decimal(0)
    for r in csv.DictReader(io.StringIO(data)):
        key=r["contract_no"].strip()
        if not key.startswith(day.replace("-","")) or key in seen or r["date"]!=day: raise ValueError("Contract date or duplicate mismatch "+day)
        seen.add(key); count+=1; qty+=int(r["quantity"].replace(",","")); amount+=Decimal(r["amount"].replace(",",""))
    if not count: raise ValueError("Empty session "+day)
    return io.StringIO(data),dict(date=day,sha256=hashlib.sha256(raw).hexdigest(),quantity=qty,turnover=str(amount),unique_contracts=count,independently_verified=False)

def main():
    now=datetime.now(ZoneInfo("Asia/Kathmandu"))
    rows=list(csv.DictReader(io.StringIO(read(PRICE+"NEPSE_INDEX.csv").decode("utf-8-sig"))))
    days=select_sessions(rows,now)
    manifest={r["date"]:r for r in json.loads(read(BASE+"docs/api/floorsheet/index.json"))}
    missing=[day for day in days if day not in manifest]
    Path("rolling-status.json").write_text(json.dumps(dict(checked_at=now.isoformat(),sessions=days,missing=missing,officially_verified=False,status="blocked" if missing else "checking"),indent=2))
    if missing: raise ValueError("Missing required floorsheets: "+", ".join(missing))
    files={}; reports=[]; seen=set()
    for day in days:
        if day not in manifest: raise ValueError("Missing required floorsheet "+day)
        files[day],report=audit(read(BASE+"data/floorsheet/floorsheet_"+day+".csv"),day,manifest[day]["size_bytes"],seen)
        reports.append(report)
    flows=aggregate(files,days,confirmed_complete=True)
    if sum(r["buy_quantity"] for r in flows)!=sum(r["quantity"] for r in reports): raise ValueError("Quantity mismatch")
    Path("floorsheet-audit.json").write_text(json.dumps(reports))
    Path("broker-flow-report.json").write_text(json.dumps(dict(sessions=days,source="third-party archive; benchmark-aligned, not officially verified",independently_verified=False,signals=[],flows=flows)))
if __name__=="__main__": main()
