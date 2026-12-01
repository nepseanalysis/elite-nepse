"""Join observed broker flows to price histories without treating them as holdings."""
from v12_smart_money import screen

def evaluate(prices_by_symbol, broker_report):
    window=broker_report.get("windows",{}).get("3",broker_report.get("windows",{}).get(3,{}))
    dates=window.get("dates",[])
    grouped={}
    for row in window.get("flows",[]):
        grouped.setdefault(row["symbol"],[]).append(row)
    results=[]
    for symbol, rows in sorted(prices_by_symbol.items()):
        flows=grouped.get(symbol,[])
        if not flows or len(dates)!=3:
            results.append({"symbol":symbol,"status":"NO TRADE","reason":"Missing three-session broker coverage"})
            continue
        # Archive provenance is not independent verification.
        result=screen(rows,{"dates":dates,"flows":flows},verified=False)
        results.append({"symbol":symbol,**result})
    return {"verified":False,"results":results,"note":"Research only; official reconciliation required."}
