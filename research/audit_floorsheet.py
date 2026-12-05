import csv, io, json, hashlib
from decimal import Decimal
from urllib.request import urlopen
from pathlib import Path
DAYS=["2026-11-25","2026-11-26","2026-11-27"]
BASE="https://raw.githubusercontent.com/SamirWagle/Nepse-All-Scraper/main/"
def main():
    index=json.load(urlopen(BASE+"docs/api/floorsheet/index.json",timeout=60))
    manifest={r["date"]:r for r in index}
    report=[]
    for day in DAYS:
        raw=urlopen(BASE+"data/floorsheet/floorsheet_"+day+".csv",timeout=120).read()
        seen=set(); mismatches=0; turnover=Decimal(0); quantity=0; duplicates=0
        for r in csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))):
            key=r["contract_no"]
            if key in seen:
                duplicates+=1
                continue
            seen.add(key)
            q=int(r["quantity"].replace(",",""))
            amount=Decimal(r["amount"].replace(",",""))
            rate=Decimal(r["rate"].replace(",",""))
            if r["date"]!=day or q<=0 or abs(q*rate-amount)>Decimal("0.01"): mismatches+=1
            turnover+=amount;quantity+=q
        report.append(dict(date=day,bytes=len(raw),manifest_bytes=manifest[day]["size_bytes"],sha256=hashlib.sha256(raw).hexdigest(),unique_contracts=len(seen),duplicates=duplicates,invalid=mismatches,quantity=quantity,turnover=str(turnover),independently_verified=False))
    Path("floorsheet-audit.json").write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))
if __name__=="__main__":main()
