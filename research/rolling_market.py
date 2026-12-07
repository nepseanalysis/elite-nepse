import csv, io, json, hashlib, os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from pathlib import Path
from decimal import Decimal
from urllib.request import urlopen
from urllib.parse import urlsplit
from decimal import InvalidOperation
from audit_floorsheet import BASE
from multi_factor import BASE as PRICE
from broker_intelligence import aggregate, rank_flows
from recover_floorsheet import recover
from benchmark_provenance import verify_evidence

# Scheduled runs use the development checkout even when the workflow runs from main.
EXCLUDED_SESSION_DATES = frozenset(("2026-12-02", "2026-12-03", "2026-12-04"))

def select_sessions(rows, now, excluded_dates=()):
    today = now.date()
    sessions = set()
    for row in rows:
        if row["published_date"] in excluded_dates:
            continue
        day = datetime.fromisoformat(row["published_date"]).date()
        if day.weekday() >= 5 or day > today or (day == today and now.hour < 16):
            continue
        if float(row["close"]) > 0:
            sessions.add(day)
    days = sorted(sessions)
    if len(days) < 3 or (today - days[-1]).days > 4:
        raise ValueError("Missing or stale benchmark")
    return [day.isoformat() for day in days[-3:]]

def read(url):
    with urlopen(url,timeout=120) as f: return f.read()

def audit(raw,day,size,seen):
    if len(raw)!=size: raise ValueError("Archive size mismatch "+day)
    data=raw.decode("utf-8-sig")
    count=qty=0; amount=Decimal(0)
    for r in csv.DictReader(io.StringIO(data)):
        key=r["contract_no"].strip()
        if not key.startswith(day.replace("-","")) or key in seen or r["date"]!=day: raise ValueError("Contract date or duplicate mismatch "+day)
        seen.add(key); count+=1; qty+=int(r["quantity"].replace(",","")); amount+=Decimal(r["amount"].replace(",",""))
    if not count: raise ValueError("Empty session "+day)
    return io.StringIO(data),dict(date=day,sha256=hashlib.sha256(raw).hexdigest(),quantity=qty,turnover=str(amount),unique_contracts=count,independently_verified=False)

def market_benchmark(day, evidence):
    record=evidence.get(day)
    if not isinstance(record,dict) or record.get("independently_verified") is not True:
        raise ValueError("Independent contract count unavailable for "+day)
    count=record.get("contract_count")
    try:
        turnover=Decimal(str(record.get("turnover","NaN")))
    except InvalidOperation as exc:
        raise ValueError("Malformed benchmark turnover") from exc
    sources=record.get("sources",[])
    if record.get("scope")!="total_market" or type(count) is not int or count<=0 or not turnover.is_finite() or turnover<=0:
        raise ValueError("Invalid market benchmark for "+day)
    if not isinstance(sources,list):
        raise ValueError("Malformed benchmark sources")
    origins=set()
    hosts=set()
    for source in sources:
        if not isinstance(source,dict) or not isinstance(source.get("url"),str) or not isinstance(source.get("origin"),str):
            raise ValueError("Malformed benchmark source")
        url=urlsplit(source["url"])
        if url.scheme!="https" or not url.hostname or url.username or url.password:
            raise ValueError("Invalid benchmark source URL")
        try:
            source_turnover=Decimal(str(source.get("turnover","NaN")))
        except InvalidOperation as exc:
            raise ValueError("Malformed source turnover") from exc
        if not source_turnover.is_finite() or type(source.get("contract_count")) is not int:
            raise ValueError("Invalid source totals")
        hosts.add(url.hostname.lower().removeprefix("www."))
        if source.get("date")!=day or source.get("scope")!="total_market" or source.get("contract_count")!=count or source_turnover!=turnover or source.get("authorized") is not True or not source.get("url","").startswith("https://") or not source.get("origin"):
            raise ValueError("Conflicting or unauthorized benchmark source")
        origins.add(source["origin"])
    if len(origins)<2 or len(hosts)<2:
        raise ValueError("Two independent benchmark origins required")
    return count,turnover

def benchmark_count(day, expected, evidence):
    count,turnover=market_benchmark(day,evidence)
    if turnover!=Decimal(str(expected)):
        raise ValueError("Benchmark turnover mismatch")
    return count

def main():
    now=datetime.now(ZoneInfo("Asia/Kathmandu"))
    days=[]
    excluded_dates = sorted(EXCLUDED_SESSION_DATES.union(
        os.environ.get("V12_EXCLUDED_SESSION_DATES", "").split()
    ))
    status_path=Path("rolling-status.json")
    try:
        rows=list(csv.DictReader(io.StringIO(read(PRICE+"NEPSE_INDEX.csv").decode("utf-8-sig"))))
        days=select_sessions(rows,now,excluded_dates)
        manifest={r["date"]:r for r in json.loads(read(BASE+"docs/api/floorsheet/index.json"))}
        evidence_path=Path('research/verified-session-totals.json')
        evidence=json.loads(evidence_path.read_text()) if evidence_path.exists() else {}
    except Exception as exc:
        status_path.write_text(json.dumps(dict(
            checked_at=now.isoformat(), sessions=days, excluded_sessions=excluded_dates,
            reason=str(exc) or type(exc).__name__,
            officially_verified=False, status="blocked", signals=[],
            fallback="Preserve previously published dashboard; no new signals",
        ),indent=2))
        raise
    missing=[day for day in days if day not in manifest]
    status_path.write_text(json.dumps(dict(checked_at=now.isoformat(),sessions=days,missing_collection_labels=missing,officially_verified=False,status="checking"),indent=2))
    files={}; reports=[]; failures={}
    for day in days:
        try:
            expected=next(r["traded_amount"] for r in rows if r["published_date"]==day)
            count,market_turnover=market_benchmark(day,evidence)
            registry=json.loads(Path("research/approved-benchmark-providers.json").read_text())
            for source in evidence[day]["sources"]:
                verify_evidence(source,registry,Path("research/benchmark-evidence"))
            session_file,report=recover(day,manifest,read,BASE,market_turnover,expected_count=count)
            report["index_turnover"]=str(expected)
            report["benchmark_sources"]=evidence[day]["sources"]
        except Exception as exc:
            failures[day]=str(exc) or type(exc).__name__
            continue
        files[day]=session_file
        reports.append(report)
    if failures:
        first_failed=next(iter(failures))
        Path("rolling-status.json").write_text(json.dumps(dict(
            checked_at=now.isoformat(), sessions=days, missing_collection_labels=missing,
            excluded_sessions=excluded_dates,
            failed_session=first_failed, reason=failures[first_failed], session_failures=failures,
            completed_sessions=list(files), officially_verified=False, status="blocked", signals=[],
            fallback="Preserve previously published dashboard; no new signals",
        ),indent=2))
        raise ValueError(f"Rolling market blocked on {len(failures)} of {len(days)} sessions. See rolling-status.json.")
    coverage={}
    try:
        flows=aggregate(files,days,confirmed_complete=True,coverage=coverage)
        if coverage["total_quantity"] != sum(r["quantity"] for r in reports) or sum(r["buy_quantity"] for r in flows)+coverage["excluded_quantity"] != coverage["total_quantity"] or sum(r["sell_quantity"] for r in flows)+coverage["excluded_quantity"] != coverage["total_quantity"]:
            raise ValueError("Quarantine-aware quantity mismatch")
        if coverage["total_contracts"] != sum(r["unique_contracts"] for r in reports) or Decimal(coverage["total_turnover"]) != sum(Decimal(r["turnover"]) for r in reports):
            raise ValueError("Coverage totals mismatch")
        rankings=rank_flows(flows)
    except Exception as exc:
        status_path.write_text(json.dumps(dict(
            checked_at=now.isoformat(), sessions=days, excluded_sessions=excluded_dates,
            missing_collection_labels=missing, reason=str(exc) or type(exc).__name__,
            officially_verified=False, status="blocked", signals=[],
            fallback="Preserve previously published dashboard; no new signals",
        ),indent=2))
        raise
    ranking_status="available" if rankings else "withheld: incomplete identity coverage or no net activity"
    Path("floorsheet-audit.json").write_text(json.dumps(reports))
    Path("broker-flow-report.json").write_text(json.dumps(dict(sessions=days,source="two reconciled third-party archives; not officially verified",independently_verified=False,signals=[],coverage=coverage,flows=flows,rankings=rankings,ranking_status=ranking_status,ranking_sessions=days)))
    status_path.write_text(json.dumps(dict(checked_at=now.isoformat(),sessions=days,excluded_sessions=excluded_dates,missing_collection_labels=missing,officially_verified=False,status="reconciled",coverage=coverage,signals=[]),indent=2))
if __name__=="__main__": main()
