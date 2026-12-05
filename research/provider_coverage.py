import json,re
from pathlib import Path
from urllib.request import urlopen
from collections import defaultdict
from rolling_market import select_sessions, PRICE, read
from datetime import datetime
from zoneinfo import ZoneInfo
import csv,io

def missing_sessions(days, groups):
    if "error" in groups:
        return None
    files=[p for group, info in groups.items()
           for p in info.get("required_files",[])
           if "floorsheet" in p.lower() and p.lower().endswith((".csv",".csv.gz",".parquet"))]
    return [day for day in days if not any(day in p for p in files)]

def main():
    days=select_sessions(list(csv.DictReader(io.StringIO(read(PRICE+"NEPSE_INDEX.csv").decode("utf-8-sig")))),datetime.now(ZoneInfo("Asia/Kathmandu")))
    out={"required_sessions":days,"providers":{}}
    for name in ("urekmazino69/Nepse-floorsheet-and-indices","AnkitSanjyal/nepse-market-data"):
        try:
            meta=json.loads(read("https://huggingface.co/api/datasets/"+name))
            groups=defaultdict(list)
            for f in meta.get("siblings",[]):
                p=f["rfilename"]; d=re.search(r"\d{4}-\d{2}-\d{2}",p)
                if d: groups[p.split("/")[0]].append((d.group(),p))
            out["providers"][name]={k:dict(first=min(d for d,p in v),last=max(d for d,p in v),sessions=len(set(d for d,p in v)),required_files=[p for d,p in v if d in days]) for k,v in groups.items()}
        except Exception as e: out["providers"][name]={"error":str(e)}
    out["missing_floorsheet_sessions"]={name:missing_sessions(days,groups) for name,groups in out["providers"].items()}
    Path("provider-coverage.json").write_text(json.dumps(out,indent=2))
if __name__=="__main__": main()
