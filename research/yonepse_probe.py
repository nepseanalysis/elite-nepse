import json
from decimal import Decimal
from pathlib import Path
from urllib.request import urlopen
import hashlib

BASE="https://raw.githubusercontent.com/Shubhamnpk/yonepse/main/data/floor_sheet/daily/"
def audit(raw,day):
    data=json.loads(raw,parse_float=Decimal)
    if data["date"]!=day or data["columns"]!=["contractId","stockId","buyer","seller","qty","rate","amount","time"]:
        raise ValueError("Unexpected schema or date")
    seen=set(); qty=0; total=Decimal(0)
    for contract,stock,buyer,seller,q,rate,amount,time in data["transactions"]:
        if type(contract) is not int or not str(contract).startswith(day.replace("-","")) or contract in seen:
            raise ValueError("Invalid or duplicate contract")
        if any(type(v) is not int or v<=0 for v in (stock,buyer,seller,q)):
            raise ValueError("Invalid transaction fields")
        rate=Decimal(rate); amount=Decimal(amount)
        if not rate.is_finite() or not amount.is_finite() or rate<=0 or amount<=0 or abs(q*rate-amount)>Decimal("0.01"):
            raise ValueError("Invalid amount")
        seen.add(contract); qty+=q; total+=amount
    if not seen or len(seen)!=data["totalTrades"] or qty!=data["totalQty"] or abs(total-Decimal(data["totalAmount"]))>Decimal("0.01"):
        raise ValueError("Header totals mismatch")
    return dict(date=day,contracts=len(seen),quantity=qty,turnover=str(total),sha256=hashlib.sha256(raw).hexdigest(),officially_verified=False)

def main():
    reports=[]
    for day in ("2026-11-30","2026-12-01","2026-12-02"):
        try:
            with urlopen(BASE+day+".json",timeout=120) as f:
                reports.append(audit(f.read(),day))
        except Exception as exc:
            reports.append(dict(date=day,error=str(exc)))
    Path("yonepse-audit.json").write_text(json.dumps(reports,indent=2))
if __name__=="__main__": main()
