import json
from decimal import Decimal
from pathlib import Path
from urllib.request import urlopen
import hashlib
import re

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

def quarantine(raw, day, approved_mapping):
    """Audit all trades first; only externally approved IDs enter symbol rows."""
    report = audit(raw,day)
    if not isinstance(approved_mapping,dict) or any(type(k) is not int or k<=0 or not isinstance(v,str) or not re.fullmatch(r"[A-Z0-9]+(?:[0-9]{2}/[0-9]{2})?",v) for k,v in approved_mapping.items()) or len(set(approved_mapping.values()))!=len(approved_mapping):
        raise ValueError("Invalid approved security mapping")
    data=json.loads(raw,parse_float=Decimal)
    accepted=[]; unknown={}; accepted_qty=0; accepted_amount=Decimal(0)
    for contract,sid,buyer,seller,q,rate,amount,_ in data["transactions"]:
        if sid not in approved_mapping:
            item=unknown.setdefault(sid,dict(contracts=0,quantity=0,turnover=Decimal(0)))
            item["contracts"]+=1; item["quantity"]+=q; item["turnover"]+=Decimal(amount)
            continue
        accepted.append(dict(date=day,contract_no=str(contract),stock_symbol=approved_mapping[sid],buyer=str(buyer),seller=str(seller),quantity=str(q),rate=str(rate),amount=str(amount)))
        accepted_qty+=q; accepted_amount+=Decimal(amount)
    blocked=[dict(security_id=sid,contracts=v["contracts"],quantity=v["quantity"],turnover=str(v["turnover"])) for sid,v in sorted(unknown.items())]
    report.update(mapped_contracts=len(accepted),mapped_quantity=accepted_qty,mapped_turnover=str(accepted_amount),quarantined=blocked,quarantined_contracts=sum(v["contracts"] for v in blocked),contract_coverage=len(accepted)/report["contracts"],signal_eligible=False,signals=[])
    return accepted,report

def main():
    reports=[]
    for day in ("2026-11-30","2026-12-01","2026-12-02"):
        try:
            with urlopen(BASE+day+".json",timeout=120) as f:
                _, report = quarantine(f.read(),day,{})
                reports.append(report)
        except Exception as exc:
            reports.append(dict(date=day,error=str(exc)))
    Path("yonepse-audit.json").write_text(json.dumps(reports,indent=2))
if __name__=="__main__": main()
