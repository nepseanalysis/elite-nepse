"""Explicit research adapter; does not authorize production signals."""
import csv
import io
import json
from decimal import Decimal
from test_mapping_integrity import verify_evidence
from broker_intelligence import aggregate

def research_broker_flows(raw_evidence, expected_digest, sessions, raw_sessions, *, confirmed_complete=False):
    mappings = verify_evidence(raw_evidence, expected_digest)
    files = {}
    for day, raw in raw_sessions.items():
        data = json.loads(raw, parse_float=Decimal)
        if data["date"] != day or data["columns"] != ["contractId","stockId","buyer","seller","qty","rate","amount","time"]:
            raise ValueError("Invalid session schema")
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["date","contract_no","stock_symbol","buyer","seller","quantity","rate","amount"])
        for contract, sid, buyer, seller, qty, rate, amount, _ in data["transactions"]:
            if str(sid) not in mappings:
                raise ValueError("Unverified security ID: "+str(sid))
            writer.writerow([day,contract,mappings[str(sid)],buyer,seller,qty,rate,amount])
        buf.seek(0)
        files[day] = buf
    return {"scope":"research-only","officially_verified":False,"flows":aggregate(files,sessions,confirmed_complete=confirmed_complete)}


def provenance_broker_flows(observations, trusted_registry, raw_evidence, sessions, raw_sessions, *, confirmed_complete=False):
    """Research-only, fail closed on incomplete identity coverage."""
    from test_mapping_integrity import promotion_candidates
    from yonepse_probe import quarantine
    if len(sessions)!=3 or sorted(set(sessions))!=list(sessions) or set(raw_sessions)!=set(sessions) or not confirmed_complete:
        raise ValueError("Require three independently validated sessions")
    mappings=promotion_candidates(observations,trusted_registry,raw_evidence)
    files={}; coverage=[]
    for day in sessions:
        rows,report=quarantine(raw_sessions[day],day,mappings)
        coverage.append(report)
        buf=io.StringIO()
        writer=csv.DictWriter(buf,fieldnames=["date","contract_no","stock_symbol","buyer","seller","quantity","rate","amount"])
        writer.writeheader()
        writer.writerows(rows)
        buf.seek(0)
        files[day]=buf
    complete=all(r["quarantined_contracts"]==0 for r in coverage)
    flows=aggregate(files,sessions,confirmed_complete=True) if complete else []
    return dict(scope="research-only",officially_verified=False,signal_eligible=False,signals=[],flows=flows,coverage=coverage,status="research-reconciled" if complete else "blocked-unresolved-identities")
