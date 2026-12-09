import csv, io, hashlib
from decimal import Decimal
from urllib.request import urlopen
import json
import gzip
from urllib.parse import quote
from broker_intelligence import aggregate
from completeness import validate_totals

DATASET="urekmazino69/Nepse-floorsheet-and-indices"
ALT="https://huggingface.co/datasets/"+DATASET+"/resolve/main/"

def parquet_csv(raw,day,preserve_ids=False):
    import pyarrow.parquet as pq
    mapping=["business_date","contract_id","stock_symbol","buyer_member_id","seller_member_id","contract_quantity","contract_rate","contract_amount"]
    parquet=pq.ParquetFile(io.BytesIO(raw))
    has_id=preserve_ids and "security_id" in parquet.schema_arrow.names
    table=parquet.read(columns=mapping+(["security_id"] if has_id else []),use_threads=False)
    buf=io.StringIO(); w=csv.writer(buf); w.writerow(FIELDS+(["security_id"] if has_id else []))
    for row in table.to_pylist(): w.writerow([row[k] for k in mapping]+([row["security_id"]] if has_id else []))
    result=buf.getvalue().encode()
    normalize(result,day)
    return result

def socrate_csv(raw,day):
    buf=io.StringIO(); w=csv.DictWriter(buf,fieldnames=FIELDS); w.writeheader()
    for r in csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))):
        q=Decimal(r["quantity"])
        if not q.is_finite() or q<=0 or q!=q.to_integral_value(): raise ValueError("Invalid integral quantity")
        w.writerow(dict(date=r["date"],contract_no=r["transaction"],stock_symbol=r["symbol"],buyer=r["buyer"],seller=r["seller"],quantity=str(int(q)),rate=r["rate"],amount=r["amount"]))
    result=buf.getvalue().encode()
    normalize(result,day)
    return result

def secondary(read,day,validate=None):
    errors=[]
    for dataset in (DATASET,"AnkitSanjyal/nepse-market-data"):
        try:
            meta=json.loads(read("https://huggingface.co/api/datasets/"+dataset))
            paths=[r["rfilename"] for r in meta.get("siblings",[]) if (r["rfilename"].lower().endswith((".csv",".csv.gz")) or (r["rfilename"].startswith("floorsheet/") and r["rfilename"].endswith(".parquet"))) and (day in r["rfilename"] or day.replace("-","") in r["rfilename"])]
            if len(paths)!=1: raise ValueError("dated CSV matches="+str(paths)+"; sample files="+str([r["rfilename"] for r in meta.get("siblings",[])][:12]))
            raw=read("https://huggingface.co/datasets/"+dataset+"/resolve/main/"+quote(paths[0],safe="/"))
            if paths[0].endswith(".gz"): raw=gzip.decompress(raw)
            if paths[0].endswith(".parquet"): raw=parquet_csv(raw,day,preserve_ids=True)
            rows=normalize(raw,day)
            if validate is not None: validate(rows)
            return raw
        except Exception as e: errors.append(dataset+": "+str(e))
    try:
        raw=read("https://raw.githubusercontent.com/socrateai-official/nepse-open-data/main/floorsheet/floorsheet_"+day+".csv")
        result=socrate_csv(raw,day)
        if validate is not None: validate(normalize(result,day))
        return result
    except Exception as e:
        errors.append("socrateai-official/nepse-open-data: "+str(e))
    raise ValueError("Secondary archive unavailable for "+day+": "+"; ".join(errors))
FIELDS=["date","contract_no","stock_symbol","buyer","seller","quantity","rate","amount"]

def normalize(raw, day, collection_label=False):
    rows={}
    for r in csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))):
        key=r["contract_no"].strip()
        declared=r.get("calculation_date",r.get("date",""))[:10]
        if not key.isascii() or not key.isdigit() or len(key) <= 8 or not key.startswith(day.replace("-","")) or (not collection_label and declared!=day):
            raise ValueError("Contract date mismatch")
        v=(day,key,r["stock_symbol"].strip().upper(),str(int(r["buyer"])),str(int(r["seller"])),str(int(r["quantity"].replace(",",""))),str(Decimal(r["rate"].replace(",","")).normalize()),str(Decimal(r["amount"].replace(",","")).normalize()))
        q=int(v[5]); rate=Decimal(v[6]); amount=Decimal(v[7])
        if q<=0 or not rate.is_finite() or not amount.is_finite() or rate<=0 or amount<=0 or abs(q*rate-amount)>Decimal("0.01") or int(v[3])<=0 or int(v[4])<=0 or not v[2]: raise ValueError("Invalid transaction totals")
        if key in rows: raise ValueError("Duplicate contract")
        rows[key]=v
    if not rows: raise ValueError("Empty dataset")
    return rows

def explicit_ids(raw,day,collection_label=False):
    normalized=normalize(raw,day,collection_label)
    ids={}
    for row in csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))):
        value=row.get("security_id")
        if value is None or not value.strip():
            continue
        value=value.strip()
        if not value.isascii() or not value.isdigit() or int(value)<=0:
            raise ValueError("Invalid explicit security ID")
        key=row["contract_no"].strip()
        if key not in normalized:
            raise ValueError("Security ID without contract")
        ids[key]=str(int(value))
    return ids

def attach_explicit_ids(buf, *sources):
    ids={}
    for source in sources:
        for key,value in source.items():
            if key in ids and ids[key]!=value:
                raise ValueError("Conflicting explicit security IDs")
            ids[key]=value
    if not ids:
        return buf
    rows=list(csv.DictReader(buf))
    if not ids.keys() <= {r["contract_no"] for r in rows}:
        raise ValueError("Unreconciled security ID")
    result=io.StringIO()
    writer=csv.DictWriter(result,fieldnames=FIELDS+["security_id"])
    writer.writeheader()
    for row in rows:
        writer.writerow(dict(row,security_id=ids.get(row["contract_no"],"")))
    result.seek(0)
    return result

def reconcile(a,b,day):
    if a!=b: raise ValueError("Provider contract sets or values disagree")
    buf=io.StringIO(); w=csv.writer(buf); w.writerow(FIELDS); w.writerows(a[k] for k in sorted(a)); buf.seek(0)
    return buf

def validated_superset(primary,alt,day,expected_turnover):
    if not primary or not primary.keys() <= alt.keys() or any(alt[k]!=v for k,v in primary.items()):
        raise ValueError("Provider contracts conflict or primary contracts missing")
    expected=Decimal(str(expected_turnover))
    total=sum(Decimal(v[7]) for v in alt.values())
    if not expected.is_finite() or expected<=0 or abs(total-expected)>Decimal("0.02"):
        raise ValueError("Benchmark turnover mismatch")
    return reconcile(alt,alt,day)

def archive_session(raw):
    from datetime import datetime
    counts = {}
    for row in csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))):
        key = row["contract_no"].strip()
        if not key.isascii() or not key.isdigit() or len(key) <= 8:
            raise ValueError("Malformed contract ID")
        day = datetime.strptime(key[:8], "%Y%m%d").date().isoformat()
        counts[day] = counts.get(day, 0) + 1
    if len(counts) != 1:
        raise ValueError("Empty or mixed trading sessions: "+json.dumps(counts))
    return next(iter(counts))

def candidate_labels(day, manifest):
    from datetime import date
    target = date.fromisoformat(day)
    return sorted(manifest, key=lambda label: (abs((date.fromisoformat(label)-target).days), label))[:7]

def recover(day,manifest,read,base,expected_turnover=None,expected_count=None):
    try:
        alt_raw=secondary(read,day,lambda rows: validate_totals(rows,expected_count,expected_turnover))
        alt=normalize(alt_raw,day)
        alt_ids=explicit_ids(alt_raw,day)
    except Exception as exc:
        evidence=[]
        for label in candidate_labels(day, manifest):
            try:
                raw=read(base+"data/floorsheet/floorsheet_"+label+".csv")
                if len(raw)!=manifest[label]["size_bytes"]: raise ValueError("Size mismatch")
                actual=archive_session(raw)
                if actual != day: raise ValueError(f"Collection {label} contains trading session {actual}, expected {day}")
                primary=normalize(raw,day,collection_label=True)
                total=sum(Decimal(v[7]) for v in primary.values())
                evidence.append(dict(collection_date=label,contracts=len(primary),turnover=str(total),sha256=hashlib.sha256(raw).hexdigest(),gap=str(Decimal(str(expected_turnover))-total) if expected_turnover is not None else None))
            except Exception as err:
                evidence.append(dict(collection_date=label,error=str(err)))
        raise ValueError(f"{exc}; primary evidence={json.dumps(evidence)}") from exc
    errors=[]
    for label in candidate_labels(day, manifest):
        try:
            raw=read(base+"data/floorsheet/floorsheet_"+label+".csv")
            if len(raw)!=manifest[label]["size_bytes"]: raise ValueError("Size mismatch")
            actual=archive_session(raw)
            if actual != day: raise ValueError(f"Collection {label} contains trading session {actual}, expected {day}")
            primary=normalize(raw,day,collection_label=True)
            validate_totals(alt,expected_count,expected_turnover)
            buf=validated_superset(primary,alt,day,expected_turnover)
            buf=attach_explicit_ids(buf,explicit_ids(raw,day,True),alt_ids)
            return buf,dict(date=day,collection_date=label,unique_contracts=len(alt),quantity=sum(int(v[5]) for v in alt.values()),turnover=str(sum(Decimal(v[7]) for v in alt.values())),added_contracts=len(alt)-len(primary),benchmark_turnover=str(expected_turnover),sha256=hashlib.sha256(raw).hexdigest(),independently_verified=False,agreement="third-party contract overlap; supplied count and exact turnover matched")
        except Exception as e: errors.append(label+": "+str(e))
    raise ValueError("Unreconciled "+day+": "+"; ".join(errors))

def compare_authorized_csv(primary_raw, secondary_raw, day, expected_turnover):
    """Compare locally supplied canonical CSVs; caller must have data usage rights.
    No network access or publication is performed here.
    """
    primary = normalize(primary_raw, day, collection_label=True)
    secondary_rows = normalize(secondary_raw, day)
    missing = secondary_rows.keys() - primary.keys()
    absent = primary.keys() - secondary_rows.keys()
    conflicts = sorted(k for k in primary.keys() & secondary_rows.keys()
                       if primary[k] != secondary_rows[k])
    expected = Decimal(str(expected_turnover))
    if not expected.is_finite() or expected <= 0:
        raise ValueError("Invalid expected turnover")
    primary_total = sum(Decimal(v[7]) for v in primary.values())
    secondary_total = sum(Decimal(v[7]) for v in secondary_rows.values())
    report = dict(date=day, primary_contracts=len(primary),
                  secondary_contracts=len(secondary_rows),
                  additional_ids=sorted(missing), absent_ids=sorted(absent),
                  conflict_ids=conflicts,
                  additional_turnover=str(sum((Decimal(secondary_rows[k][7]) for k in missing), Decimal(0))),
                  primary_gap=str(expected-primary_total),
                  secondary_gap=str(expected-secondary_total),
                  officially_verified=False)
    try:
        validated_superset(primary, secondary_rows, day, expected)
    except ValueError as exc:
        report.update(status="blocked", reason=str(exc))
    else:
        report.update(status="reconciled")
    return report

def main(argv=None):
    import argparse
    import datetime
    import sys
    from pathlib import Path
    parser = argparse.ArgumentParser(description="Compare authorized local floorsheet CSV files; no publication")
    parser.add_argument("--primary", required=True, type=Path)
    parser.add_argument("--secondary", required=True, type=Path)
    parser.add_argument("--date", required=True)
    parser.add_argument("--turnover", required=True)
    parser.add_argument("--authorized", required=True, action="store_true",
                        help="Confirm permission to use both files locally")
    args = parser.parse_args(argv)
    try:
        if datetime.date.fromisoformat(args.date).isoformat() != args.date:
            raise ValueError("Use YYYY-MM-DD")
        if args.primary.resolve() == args.secondary.resolve():
            raise ValueError("Supply distinct source files")
        primary, secondary = args.primary.read_bytes(), args.secondary.read_bytes()
        report = compare_authorized_csv(primary, secondary, args.date, args.turnover)
        report.update(primary_sha256=hashlib.sha256(primary).hexdigest(),
                      secondary_sha256=hashlib.sha256(secondary).hexdigest(),
                      authorization="caller attested; not independently verified")
    except (ValueError, OSError, ArithmeticError, KeyError, TypeError, csv.Error) as exc:
        print(json.dumps({"status":"blocked","reason":str(exc),"officially_verified":False}))
        return 2
    print(json.dumps(report, indent=2))
    return 0 if report["status"] == "reconciled" else 2

if __name__ == "__main__":
    raise SystemExit(main())
