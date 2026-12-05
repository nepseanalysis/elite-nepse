"""Read-only historical mapping probe; never publishes mappings."""
import json
import hashlib
from urllib.request import urlopen, Request
from urllib.parse import quote
from recover_floorsheet import parquet_csv
from test_security_mapping import match


DATASET = "AnkitSanjyal/nepse-market-data"
def read(url):
    with urlopen(Request(url, headers={"User-Agent":"EliteNEPSE-research/1"}), timeout=90) as r:
        return r.read()

def probe(DAY):
    from pathlib import Path
    from test_mapping_integrity import verify_normalized_manifest
    baseline = json.loads(Path(__file__).with_name("ankit-normalized-evidence.json").read_bytes())
    verify_normalized_manifest(baseline)
    expected = next((r for r in baseline["sessions"] if r["date"] == DAY),None)
    meta = json.loads(read("https://huggingface.co/api/datasets/"+DATASET+("/revision/"+expected["revision"] if expected else "")))
    files = [r["rfilename"] for r in meta.get("siblings", []) if r["rfilename"].startswith("floorsheet/")]
    print("Manifest floorsheet count:",len(files), "sample:",files[:10], "last:",files[-10:],flush=True)
    paths = [p for p in files if p.endswith(".parquet") and (DAY in p or DAY.replace("-","") in p)]
    print("Exact dated candidates:",paths,flush=True)
    if not paths:
        if expected is not None:
            raise RuntimeError("Committed archive missing: "+DAY)
        print("No exact dated Parquet file; no mapping promoted")
        return
    if len(paths)!=1:
        raise ValueError("Ambiguous dated files")
    revision = meta["sha"]
    if expected is not None and revision != expected["revision"]:
        raise RuntimeError("Committed archive revision mismatch: "+DAY)
    raw = read("https://huggingface.co/datasets/"+DATASET+"/resolve/"+revision+"/"+quote(paths[0],safe="/"))
    print("Source revision:",revision,"bytes:",len(raw),"SHA256:",hashlib.sha256(raw).hexdigest(),flush=True)
    csv = parquet_csv(raw,DAY)
    y = read("https://raw.githubusercontent.com/Shubhamnpk/yonepse/main/data/floor_sheet/daily/"+DAY+".json")
    print("YONEPSE SHA256:",hashlib.sha256(y).hexdigest(),flush=True)
    print("Ankit target counts",json.dumps({sid:sum(r[1]==sid for r in json.loads(y)["transactions"]) for sid in (579,609,2827)}),flush=True)
    found = match(csv.decode(),y,DAY)
    from test_security_mapping import verify_contract_identity
    normalized_digest = hashlib.sha256(csv).hexdigest()
    if parquet_csv(raw,DAY) != csv:
        raise ValueError("Non-deterministic Parquet normalization")
    print("Normalized Parquet SHA256:",normalized_digest,flush=True)
    if expected is not None:
        actual = (len(raw),hashlib.sha256(raw).hexdigest(),hashlib.sha256(y).hexdigest(),normalized_digest)
        recorded = tuple(expected[k] for k in ("bytes","raw_sha256","peer_sha256","normalized_sha256"))
        if actual != recorded:
            raise RuntimeError("Committed historical archive reproducibility mismatch: "+DAY)
        actual_counts = {str(sid):sum(r[1]==sid for r in json.loads(y)["transactions"]) for sid in (579,609,2827)}
        actual_matches = sorted((sid,symbol,count) for sid in (579,609,2827) for symbol,count in found.get(sid,{}).items())
        recorded_matches = sorted((m["sid"],m["symbol"],m["count"]) for m in expected["matches"])
        if actual_counts != expected["target_counts"] or actual_matches != recorded_matches:
            raise RuntimeError("Committed historical identity mismatch: "+DAY)
        print("Committed historical hashes and identities reproduced:",DAY,flush=True)
    for sid in (579,609,2827):
        for symbol in found.get(sid,{}):
            count = verify_contract_identity(csv,y,normalized_digest,hashlib.sha256(y).hexdigest(),DAY,sid,symbol)
            print("Recomputed historical identity",DAY,sid,symbol,count,flush=True)
    print("Target matches:",json.dumps({k:v for k,v in found.items() if k in (579,609,2827)},sort_keys=True),flush=True)


def probe_zeutonx():
    from test_mapping_integrity import normalize_zeutonx
    for day, revision in (("2026-11-27","7a1a94cdf3e1325b9376d8f48daa065239880b4b"),("2026-11-30","805e7a50fb78e242becb716f086564193aa71142"),("2026-12-02","eb7ea458070fab7dea6c17276e029ce40a5b1856")):
        try:
            path = "data/floorsheet/daily/2026/floorsheet_"+day+".csv.gz"
            raw = read("https://raw.githubusercontent.com/zeutonx/NEPSE-Data/"+revision+"/"+path)
            y = read("https://raw.githubusercontent.com/Shubhamnpk/yonepse/main/data/floor_sheet/daily/"+day+".json")
            print("Zeutonx",day,revision,len(raw),hashlib.sha256(raw).hexdigest(),"YONEPSE",hashlib.sha256(y).hexdigest(),flush=True)
            import gzip, csv, io, re
            rows = list(csv.DictReader(io.StringIO(gzip.decompress(raw).decode("utf-8-sig"))))
            invalid = sorted({r["symbol"] for r in rows if not re.fullmatch(r"[A-Z0-9]+(?:[0-9]{2}/[0-9]{2})?",r["symbol"])})
            print("Zeutonx invalid symbols",json.dumps(invalid[:100]),"count",len(invalid),flush=True)
            target = [r for r in json.loads(y)["transactions"] if r[1] == 2827]
            print("YONEPSE target 2827 count",len(target),flush=True)
            found = match(normalize_zeutonx(raw,day),y,day)
            print("Zeutonx target matches",json.dumps({k:v for k,v in found.items() if k in (579,609,2827)}),flush=True)
        except (OSError, ValueError) as exc:
            print("Zeutonx probe unavailable",day,repr(exc),flush=True)


def probe_public_security_reference():
    # Public reference endpoint only; no authentication bypass or TLS override.
    url = "https://www.nepalstock.com.np/api/nots/security?nonDelisted=true"
    try:
        raw = read(url)
        from test_mapping_integrity import normalize_security_reference
        data = normalize_security_reference(raw)
        targets = {sid:data[sid] for sid in (579,609,2827) if sid in data}
        print("Public security reference",len(raw),hashlib.sha256(raw).hexdigest(),"rows",len(data),"targets",json.dumps(targets),flush=True)
    except (OSError, ValueError) as exc:
        print("Public security reference unavailable",repr(exc),flush=True)

def probe_documented_research_reference():
    # Unofficial public research endpoint; never a production authorization.
    url = "https://nepseapi.surajrimal.dev/SecurityList"
    try:
        raw = read(url)
        from test_mapping_integrity import normalize_security_reference
        print("Research SecurityList raw SHA256",hashlib.sha256(raw).hexdigest(),"bytes",len(raw),flush=True)
        data = normalize_security_reference(raw)
        targets = {sid:data[sid] for sid in (579,609,2827) if sid in data}
        print("Research SecurityList rows",len(data),"targets",json.dumps(targets),flush=True)
    except (OSError, ValueError) as exc:
        print("Research SecurityList unavailable",repr(exc),flush=True)

def probe_december_one():
    import csv, io, gzip
    from decimal import Decimal
    from recover_floorsheet import normalize, socrate_csv
    from test_mapping_integrity import normalize_zeutonx
    day="2026-12-01"
    candidates=[
        ("socrate","https://raw.githubusercontent.com/socrateai-official/nepse-open-data/main/floorsheet/floorsheet_2026-12-01.csv"),
        ("zeutonx","https://raw.githubusercontent.com/zeutonx/NEPSE-Data/eb7ea458070fab7dea6c17276e029ce40a5b1856/data/floorsheet/daily/2026/floorsheet_2026-12-01.csv.gz"),
        ("samir","https://raw.githubusercontent.com/samirwagle/Nepse-All-Scraper/main/data/floorsheet/floorsheet_2026-12-02.csv"),
        ("samir","https://raw.githubusercontent.com/samirwagle/Nepse-All-Scraper/main/data/floorsheet/floorsheet_2026-12-01.csv")]
    for provider,url in candidates:
        try:
            raw=read(url)
            print("December1 candidate",provider,url,len(raw),hashlib.sha256(raw).hexdigest(),flush=True)
            normalized=socrate_csv(raw,day) if provider=="socrate" else normalize_zeutonx(raw,day) if provider=="zeutonx" else raw
            rows=normalize(normalized,day,collection_label=provider=="samir")
            target=rows.get("2026120101001617")
            exact=bool(target and target[3:6]==("36","28","2000") and Decimal(target[6])==753 and Decimal(target[7])==1506000)
            print("December1 result",provider,"count",len(rows),"turnover",str(sum(Decimal(r[7]) for r in rows.values())),"exact",exact,"symbol",target[2] if exact else None,flush=True)
        except (OSError,ValueError,KeyError,ArithmeticError) as exc:
            print("December1 candidate unavailable",provider,url,repr(exc),flush=True)

if __name__ == "__main__":
    probe_december_one()
    probe_documented_research_reference()
    probe_public_security_reference()
    probe_zeutonx()
    for day in ("2026-08-19","2026-08-20","2026-08-21","2026-08-24","2026-08-25","2026-11-19","2026-11-20","2026-11-24","2026-11-30","2026-12-01"):
        print("Investigating:", day, flush=True)
        try:
            probe(day)
        except (OSError, ValueError) as exc:
            if day != "2026-12-01":
                raise RuntimeError("Committed historical session unavailable: "+day) from exc
            print("Historical probe unavailable",day,repr(exc),flush=True)
