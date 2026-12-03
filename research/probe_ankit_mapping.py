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
    meta = json.loads(read("https://huggingface.co/api/datasets/"+DATASET))
    files = [r["rfilename"] for r in meta.get("siblings", []) if r["rfilename"].startswith("floorsheet/")]
    print("Manifest floorsheet count:",len(files), "sample:",files[:10], "last:",files[-10:],flush=True)
    paths = [p for p in files if p.endswith(".parquet") and (DAY in p or DAY.replace("-","") in p)]
    print("Exact dated candidates:",paths,flush=True)
    if not paths:
        print("No exact dated Parquet file; no mapping promoted")
        return
    if len(paths)!=1:
        raise ValueError("Ambiguous dated files")
    revision = meta["sha"]
    raw = read("https://huggingface.co/datasets/"+DATASET+"/resolve/"+revision+"/"+quote(paths[0],safe="/"))
    print("Source revision:",revision,"bytes:",len(raw),"SHA256:",hashlib.sha256(raw).hexdigest(),flush=True)
    csv = parquet_csv(raw,DAY)
    y = read("https://raw.githubusercontent.com/Shubhamnpk/yonepse/main/data/floor_sheet/daily/"+DAY+".json")
    print("YONEPSE SHA256:",hashlib.sha256(y).hexdigest(),flush=True)
    found = match(csv.decode(),y,DAY)
    print("Target matches:",json.dumps({k:v for k,v in found.items() if k in (579,609,2827)},sort_keys=True),flush=True)

if __name__ == "__main__":
    for day in ("2026-11-20", "2026-11-30", "2026-12-01"):
        print("Investigating:", day, flush=True)
        probe(day)
