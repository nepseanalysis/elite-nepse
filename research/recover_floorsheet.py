import csv, io, hashlib
from decimal import Decimal
from urllib.request import urlopen
from broker_intelligence import aggregate

ALT="https://huggingface.co/datasets/urekmazino69/Nepse-floorsheet-and-indices/resolve/main/floorsheet/"
FIELDS=["date","contract_no","stock_symbol","buyer","seller","quantity","rate","amount"]

def normalize(raw, day, collection_label=False):
    rows={}
    for r in csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))):
        key=r["contract_no"].strip()
        declared=r.get("calculation_date",r.get("date",""))[:10]
        if not key.startswith(day.replace("-","")) or (not collection_label and declared!=day):
            raise ValueError("Contract date mismatch")
        v=(day,key,r["stock_symbol"].strip().upper(),str(int(r["buyer"])),str(int(r["seller"])),str(int(r["quantity"].replace(",",""))),str(Decimal(r["rate"].replace(",","")).normalize()),str(Decimal(r["amount"].replace(",","")).normalize()))
        if key in rows: raise ValueError("Duplicate contract")
        rows[key]=v
    if not rows: raise ValueError("Empty dataset")
    return rows

def reconcile(a,b,day):
    if a!=b: raise ValueError("Provider contract sets or values disagree")
    buf=io.StringIO(); w=csv.writer(buf); w.writerow(FIELDS); w.writerows(a[k] for k in sorted(a)); buf.seek(0)
    return buf

def recover(day,manifest,read,base):
    alt=normalize(read(ALT+day+".csv"),day)
    errors=[]
    for label in sorted(k for k in manifest if day<=k)[:4]:
        try:
            raw=read(base+"data/floorsheet/floorsheet_"+label+".csv")
            if len(raw)!=manifest[label]["size_bytes"]: raise ValueError("Size mismatch")
            primary=normalize(raw,day,collection_label=True)
            buf=reconcile(primary,alt,day)
            return buf,dict(date=day,collection_date=label,unique_contracts=len(primary),quantity=sum(int(v[5]) for v in primary.values()),turnover=str(sum(Decimal(v[7]) for v in primary.values())),sha256=hashlib.sha256(raw).hexdigest(),independently_verified=False,agreement="two third-party archives")
        except Exception as e: errors.append(label+": "+str(e))
    raise ValueError("Unreconciled "+day+": "+"; ".join(errors))
