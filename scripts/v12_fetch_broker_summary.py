"""Download bounded archive files and produce unverified broker summaries."""
import datetime,json,tempfile,pathlib,urllib.request,os
from v12_broker_flow import analyze
ROOT="https://raw.githubusercontent.com/SamirWagle/Nepse-All-Scraper/main/"
INDEX=ROOT+"docs/api/floorsheet/index.json"
def download(url,limit):
    with urllib.request.urlopen(url,timeout=60) as response:
        if response.geturl()!=url: raise ValueError("Unexpected redirect")
        data=response.read(limit+1)
    if len(data)>limit: raise ValueError("Download exceeds limit")
    return data
def main():
    index=json.loads(download(INDEX,2_000_000))
    if not isinstance(index,list): raise ValueError("Invalid index")
    entries={}
    for row in index:
        day=row["date"]
        if datetime.date.fromisoformat(day).isoformat()!=day or day in entries: raise ValueError("Invalid or duplicate date")
        entries[day]=row
    limit=int(os.environ.get('V12_SESSIONS','3'))
    if limit not in (3,5,10,20,60,120,250): raise ValueError('Unsupported session limit')
    dates=sorted(entries)[-limit:]
    if len(dates)<3: raise ValueError("Insufficient archive sessions")
    with tempfile.TemporaryDirectory() as tmp:
        files=[]
        for day in dates:
            row=entries[day]
            url=ROOT+"data/floorsheet/floorsheet_"+day+".csv"
            if row["csv_url"]!=url: raise ValueError("Unexpected archive URL")
            data=download(url,30_000_000)
            if len(data)!=row["size_bytes"]: raise ValueError("Archive size mismatch")
            path=pathlib.Path(tmp)/(day+".csv")
            path.write_bytes(data)
            files.append((day,path))
        report=analyze(files)
    report["source"]=INDEX
    report["archive_dates"]=dates
    report["requested_sessions"]=limit
    report["available_archive_sessions"]=len(entries)
    report["missing_windows"]=[n for n in (1,3,5,10,20,60,120,250) if n>len(dates)]
    report["generated_at"]=datetime.datetime.now(datetime.timezone.utc).isoformat()
    report["verified"]=False
    dest=pathlib.Path("research/generated/broker_summary.json")
    dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_text(json.dumps(report,separators=(",",":"),allow_nan=False))
if __name__=="__main__": main()
