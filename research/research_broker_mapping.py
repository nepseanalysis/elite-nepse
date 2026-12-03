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
