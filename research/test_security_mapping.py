"""Research-only exact contract mapping; never promotes to production."""
import csv
import io
import json
from collections import defaultdict, Counter
from decimal import Decimal
import unittest

def match(raw_csv, raw_json, day):
    prefix = day.replace("-", "")
    data = json.loads(raw_json, parse_float=Decimal)
    if data["date"] != day or data["columns"] != ["contractId","stockId","buyer","seller","qty","rate","amount","time"]:
        raise ValueError("Unexpected date or schema")
    rows = defaultdict(list)
    for r in csv.DictReader(io.StringIO(raw_csv)):
        if r["date"] == day and r["contract_no"].startswith(prefix):
            rows[r["contract_no"]].append(r)
    evidence = defaultdict(Counter)
    blocked = set()
    seen = set()
    for contract, sid, buyer, seller, qty, rate, amount, _ in data["transactions"]:
        key = str(contract)
        if key in seen or not key.startswith(prefix):
            raise ValueError("Duplicate or wrong-date contract")
        seen.add(key)
        candidates = rows.get(key, [])
        if not candidates:
            continue
        if len(candidates) != 1:
            blocked.add(sid)
            continue
        r = candidates[0]
        try:
            actual = tuple(Decimal(r[k].replace(",", "")) for k in ("buyer","seller","quantity","rate","amount"))
            expected = tuple(Decimal(v) for v in (buyer,seller,qty,rate,amount))
            symbol = r["stock_symbol"].strip()
            if actual != expected or not symbol:
                blocked.add(sid)
                continue
        except (ValueError, ArithmeticError):
            blocked.add(sid)
            continue
        evidence[sid][symbol] += 1
    return {sid: dict(counts) for sid, counts in evidence.items()
            if sid not in blocked and len(counts) == 1}

class MappingTests(unittest.TestCase):
    def test_matching_and_conflicts(self):
        day = "2026-12-02"
        header = "date,sn,contract_no,stock_symbol,buyer,seller,quantity,rate,amount\n"
        row = day + ",1,202612020001,ABC,1,2,10,20,200\n"
        data = {"date":day,"columns":["contractId","stockId","buyer","seller","qty","rate","amount","time"],"transactions":[[202612020001,99,1,2,10,20,200,""]]}
        raw = json.dumps(data)
        self.assertEqual(match(header+row,raw,day),{99:{"ABC":1}})
        self.assertEqual(match(header+row+row,raw,day),{})
        self.assertEqual(match(header+row.replace(",200",",201"),raw,day),{})
        self.assertEqual(match(header+row.replace("20261202","20261201"),raw,day),{})
        data["transactions"].append([202612020002,99,1,2,10,20,200,""])
        self.assertEqual(match(header+row+row.replace("0001,ABC","0002,XYZ"),json.dumps(data),day),{})
        data["transactions"].append(data["transactions"][0])
        with self.assertRaises(ValueError):
            match(header+row,json.dumps(data),day)

if __name__ == "__main__":
    unittest.main()
