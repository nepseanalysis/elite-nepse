"""Experimental multi-session broker net flow. Input: DATE=CSV arguments."""
import csv, sys, json, hashlib, datetime
from decimal import Decimal
from collections import defaultdict
def analyze(files, *, deduplicate=False):
    repairs={}
    days={}
    hashes=set()
    for date,path in files:
        datetime.date.fromisoformat(date)
        if date in days: raise ValueError("Duplicate session")
        with open(path,"rb") as f: digest=hashlib.sha256(f.read()).hexdigest()
        if digest in hashes: raise ValueError("Repeated file content")
        hashes.add(digest)
        flow=defaultdict(lambda:[0,0,Decimal(0),Decimal(0)])
        seen={}
        duplicates=0
        with open(path,encoding="utf-8-sig",newline="") as f:
            reader=csv.DictReader(f)
            names={k.strip().lower():k for k in reader.fieldnames or []}
            def col(*aliases):
                return next((names[k] for k in aliases if k in names),None)
            sym=col("stock_symbol","symbol","stock","stocksymbol")
            buy=col("buyer","buyer_broker","buyerbroker","buyer broker")
            sell=col("seller","seller_broker","sellerbroker","seller broker")
            qty=col("quantity","qty")
            rate=col("rate","price")
            contract=col("contract_no","contractno","contract number")
            day=col("date","trade_date")
            if not all((sym,buy,sell,qty,rate)): raise ValueError("Unsupported CSV schema")
            for row in reader:
                if day and row[day].strip()[:10]!=date: raise ValueError("Session mismatch")
                if contract:
                    key=row[contract].strip()
                    fingerprint=tuple((k,v) for k,v in row.items() if k.strip().lower()!="sn")
                    if key and key in seen and deduplicate and seen[key]==fingerprint:
                        duplicates+=1
                        continue
                    if not key or key in seen:
                        print(f"Contract integrity failure: date={date}, CSV line={reader.line_num}",file=sys.stderr,flush=True)
                        raise ValueError("Missing or repeated contract")
                    seen[key]=fingerprint
                s,b,z=(row[k].strip().upper() for k in (sym,buy,sell))
                q=int(row[qty].replace(",",""))
                p=Decimal(row[rate].replace(",",""))
                if not s or not b or not z or q<=0 or not p.is_finite() or p<=0: raise ValueError("Invalid trade")
                flow[s,b][0]+=q
                flow[s,b][2]+=q*p
                flow[s,z][1]+=q
                flow[s,z][3]+=q*p
        if not flow: raise ValueError("Empty session")
        days[date]=flow
        if duplicates: repairs[date]=duplicates
    result={}
    for window in (1,3,5,10,20,60,120,250):
        dates=sorted(days)[-window:]
        if len(dates)<window: continue
        totals=defaultdict(lambda:[0,0,Decimal(0),Decimal(0),0,0])
        for date in dates:
            for key,(b,s,bv,sv) in days[date].items():
                t=totals[key]
                t[0]+=b;t[1]+=s;t[2]+=bv;t[3]+=sv;t[4]+=int(b>s);t[5]+=int(s>b)
        result[window]={"dates":dates,"flows":[{"symbol":k[0],"broker":k[1],"buy_qty":t[0],"sell_qty":t[1],"net_qty":t[0]-t[1],"net_value_npr":str(t[2]-t[3]),"net_buy_days":t[4],"net_sell_days":t[5]} for k,t in sorted(totals.items())]}
    return {"duplicate_repairs":repairs,"windows":result,"verified":False,"note":"Observed trade flows, not holdings. Session completeness and official reconciliation required."}
if __name__=="__main__":
    print(json.dumps(analyze([x.split("=",1) for x in sys.argv[1:]]),indent=2))
