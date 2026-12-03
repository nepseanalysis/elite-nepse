"""Research-only evidence integrity. Expected digest must come from a trusted source."""
import hashlib
import hmac
import json
import re
import unittest

def verify_evidence(raw, expected_sha256):
    if not isinstance(raw, bytes) or not isinstance(expected_sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_sha256):
        raise ValueError("Invalid evidence or SHA-256")
    if not hmac.compare_digest(hashlib.sha256(raw).hexdigest(), expected_sha256):
        raise ValueError("Evidence digest mismatch")
    def unique(pairs):
        out = {}
        for k, v in pairs:
            if k in out:
                raise ValueError("Duplicate evidence key")
            out[k] = v
        return out
    data = json.loads(raw, object_pairs_hook=unique)
    if data.get("schema") != 1 or data.get("scope") != "research-only" or data.get("officially_verified") is not False:
        raise ValueError("Unexpected evidence scope")
    mappings = {}
    for session in data["sessions"]:
        for sid, record in session["matches"].items():
            symbol, count = record["symbol"], record["count"]
            if not re.fullmatch(r"[1-9][0-9]*", sid) or not re.fullmatch(r"[A-Z0-9]+", symbol) or type(count) is not int or count <= 0:
                raise ValueError("Invalid mapping")
            if sid in mappings and mappings[sid] != symbol:
                raise ValueError("Conflicting mapping")
            mappings[sid] = symbol
    if set(mappings) & {str(x) for x in data["unresolved"]}:
        raise ValueError("Unresolved mapping overlap")
    return mappings

class IntegrityTests(unittest.TestCase):
    def setUp(self):
        self.data = dict(schema=1, scope="research-only", officially_verified=False, sessions=[dict(matches={"99":dict(symbol="ABC",count=2)})], unresolved=[100])
    def check(self):
        raw = json.dumps(self.data).encode()
        return verify_evidence(raw, hashlib.sha256(raw).hexdigest())
    def test_valid(self):
        self.assertEqual(self.check(), {"99":"ABC"})
    def test_tampered(self):
        raw = json.dumps(self.data).encode()
        with self.assertRaises(ValueError):
            verify_evidence(raw+b" ", hashlib.sha256(raw).hexdigest())
    def test_conflict(self):
        self.data["sessions"].append(dict(matches={"99":dict(symbol="XYZ",count=1)}))
        with self.assertRaises(ValueError):
            self.check()
    def test_unresolved(self):
        self.data["unresolved"].append(99)
        with self.assertRaises(ValueError):
            self.check()
    def test_scope(self):
        self.data["officially_verified"] = True
        with self.assertRaises(ValueError):
            self.check()


    def test_broker_adapter(self):
        from research_broker_mapping import research_broker_flows
        raw = json.dumps(self.data).encode()
        digest = hashlib.sha256(raw).hexdigest()
        days = ["2026-11-23","2026-11-24","2026-11-25"]
        sessions = {d:json.dumps(dict(date=d,columns=["contractId","stockId","buyer","seller","qty","rate","amount","time"],transactions=[[int(d.replace("-","")+"0001"),99,1,2,10,20,200,""]])) for d in days}
        result = research_broker_flows(raw,digest,days,sessions,confirmed_complete=True)
        self.assertEqual(result["scope"],"research-only")
        self.assertFalse(result["officially_verified"])
        self.assertEqual(result["flows"][0]["net_quantity"],30)
        with self.assertRaises(ValueError):
            research_broker_flows(raw,digest,days,sessions)
        with self.assertRaises(ValueError):
            research_broker_flows(raw,digest,days,{d:v.replace(", 99,",", 100,") for d,v in sessions.items()},confirmed_complete=True)

if __name__ == "__main__":
    unittest.main()
