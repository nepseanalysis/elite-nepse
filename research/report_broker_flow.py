import csv, io, json, hashlib
from decimal import Decimal
from urllib.request import urlopen
from pathlib import Path
from broker_intelligence import aggregate
from audit_floorsheet import BASE, DAYS

EXPECTED={
"2026-11-25":("4424f3873bfc69d0520bb939e9ccc215924aa070181540a2355a3d4c74bd1edc",52640,16510549,"6145782364.54"),
"2026-11-26":("b2cf843d234e8336b47f662be52bdb13e64099e6dcc466fb22744415c1cbb05b",49774,14707979,"5488391090.06"),
"2026-11-27":("c08d47632ce470afd53a3361667290b56c66d451fa103cd0d76d8f7c2a22e43b",42802,13192609,"4822443361.42")}
def main():
    files={}
    for day in DAYS:
        raw=urlopen(BASE+"data/floorsheet/floorsheet_"+day+".csv",timeout=120).read()
        digest,count,qty,amount=EXPECTED[day]
        if hashlib.sha256(raw).hexdigest()!=digest: raise ValueError("Archive changed: "+day)
        data=raw.decode("utf-8-sig")
        rows=list(csv.DictReader(io.StringIO(data)))
        if len(rows)!=count or len({r["contract_no"] for r in rows})!=count or sum(int(r["quantity"].replace(",","")) for r in rows)!=qty or sum(Decimal(r["amount"].replace(",","")) for r in rows)!=Decimal(amount): raise ValueError("Audit mismatch: "+day)
        files[day]=io.StringIO(data)
    # True here authorizes internal aggregation of hash-pinned audited files only.
    # It does not represent independent official market completeness.
    flows=aggregate(files,DAYS,confirmed_complete=True)
    for symbol in {r["symbol"] for r in flows}:
        group=[r for r in flows if r["symbol"]==symbol]
        if sum(r["net_quantity"] for r in group)!=0 or sum(Decimal(r["net_amount"]) for r in group)!=0: raise ValueError("Unbalanced stock: "+symbol)
    if sum(r["buy_quantity"] for r in flows)!=sum(v[2] for v in EXPECTED.values()): raise ValueError("Aggregate quantity mismatch")
    report=dict(sessions=DAYS,source="third-party hash-pinned archive",independently_verified=False,signals=[],signal_status="BLOCKED: independent official completeness and stock history required",flows=flows)
    Path("broker-flow-report.json").write_text(json.dumps(report,indent=2))
    print("Broker-stock rows:",len(flows))
if __name__=="__main__":main()
