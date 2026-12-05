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
            if not re.fullmatch(r"[1-9][0-9]*", sid) or not re.fullmatch(r"[A-Z0-9]+(?:[0-9]{2}/[0-9]{2})?", symbol) or type(count) is not int or count <= 0:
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


def reviewed_origin(entry):
    origin = entry.get("origin")
    if not isinstance(origin,str) or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*",origin):
        raise ValueError("Invalid canonical reviewed origin")
    return origin

def promotion_candidates(observations, trusted_registry, raw_evidence):
    """Fail closed: registry is externally reviewed, never supplied by evidence."""
    from collections import defaultdict
    from datetime import date
    provider_origins = {}
    for key, entry in trusted_registry.items():
        if not isinstance(key,tuple) or len(key) != 2 or not isinstance(key[0],str) or not key[0].strip() or not isinstance(key[1],str) or not re.fullmatch(r"[0-9a-f]{64}",key[1]) or not isinstance(entry,dict):
            raise ValueError("Invalid reviewed registry entry")
        if entry.get("authorized") is True:
            origin = reviewed_origin(entry)
            if key[0] in provider_origins and provider_origins[key[0]] != origin:
                raise ValueError("Conflicting reviewed provider origins")
            provider_origins[key[0]] = origin
    groups = defaultdict(list)
    references = defaultdict(set)
    verified = set()
    for row in observations:
        sid, symbol = row["sid"], row["symbol"]
        if type(sid) is not int or sid <= 0 or not re.fullmatch(r"[A-Z0-9]+(?:[0-9]{2}/[0-9]{2})?", symbol):
            raise ValueError("Invalid identity")
        date.fromisoformat(row["date"])
        if not re.fullmatch(r"[0-9a-f]{64}", row["sha256"]):
            raise ValueError("Invalid digest")
        key = (row["provider"], row["sha256"])
        raw = raw_evidence.get(key)
        if not isinstance(raw, bytes) or not hmac.compare_digest(hashlib.sha256(raw).hexdigest(), row["sha256"]):
            raise ValueError("Missing or altered raw evidence")
        # The externally reviewed registry binds the digest to exact identities.
        entry = trusted_registry.get(key)
        if entry is not None:
            if not isinstance(entry, dict) or (sid, symbol, row["date"]) not in entry.get("identities", ()):
                raise ValueError("Identity not bound to reviewed raw evidence")
            kind = entry.get("kind", "reviewed-contract")
            if kind == "security-reference":
                if entry.get("authorized") is not True or entry.get("namespace") != "nepse-security-id":
                    raise ValueError("Unapproved security reference namespace")
                reviewed_origin(entry)
                verify_reference_identity(raw, row["sha256"], sid, symbol)
                # A reference snapshot is not a dated trade observation.
                references[sid].add(symbol)
                continue
            if kind == "dual-contract":
                from test_security_mapping import verify_contract_identity
                peer = tuple(entry["peer"])
                if len(peer) != 2 or peer[0] == key[0] or peer[1] == key[1]:
                    raise ValueError("Invalid contract peer")
                peer_entry = trusted_registry.get(peer)
                if not isinstance(peer_entry, dict) or peer_entry.get("kind") != "contract-id-source" or peer_entry.get("authorized") is not True or entry.get("authorized") is not True:
                    raise ValueError("Unapproved contract source")
                if entry.get("namespace") != "nepse-security-id" or peer_entry.get("namespace") != "nepse-security-id":
                    raise ValueError("Security ID namespace mismatch")
                if reviewed_origin(peer_entry) == reviewed_origin(entry):
                    raise ValueError("Contract sources lack distinct reviewed origins")
                if peer_entry.get("date") != row["date"]:
                    raise ValueError("Contract peer date mismatch")
                archive_format = entry.get("format")
                if archive_format == "zeutonx-gzip":
                    normalized = normalize_zeutonx(raw,row["date"]).encode()
                elif archive_format == "ankit-parquet":
                    from recover_floorsheet import parquet_csv
                    normalized = parquet_csv(raw,row["date"])
                elif archive_format == "csv":
                    normalized = raw
                else:
                    raise ValueError("Unapproved archive format")
                normalized_digest = entry.get("normalized_sha256")
                verify_contract_identity(normalized, raw_evidence.get(peer), normalized_digest, peer[1], row["date"], sid, symbol)
                verified.add((key,sid,symbol,row["date"]))
            elif kind != "reviewed-contract":
                raise ValueError("Unknown evidence kind")
        groups[sid].append(row)
    result = {}
    for sid, rows in groups.items():
        if len({r["symbol"] for r in rows} | references[sid]) != 1:
            continue
        approved = [r for r in rows if ((r["provider"],r["sha256"]),sid,r["symbol"],r["date"]) in verified]
        origins = {reviewed_origin(trusted_registry[(r["provider"], r["sha256"])]) for r in approved}
        if len(origins) >= 2 and len({r["date"] for r in approved}) >= 2 and len({r["sha256"] for r in approved}) >= 2:
            result[sid] = rows[0]["symbol"]
    return result

class ProvenanceTests(unittest.TestCase):
    def test_dual_contract_gate(self):
        rows, registry, raw = [], {}, {}
        for i, day in enumerate(("2026-11-20","2026-11-30")):
            contract = int(day.replace("-","")+"0001")
            a = ("date,sn,contract_no,stock_symbol,buyer,seller,quantity,rate,amount\n"+f"{day},1,{contract},ABC,1,2,10,20,200\n").encode()
            b = json.dumps(dict(date=day,columns=["contractId","stockId","buyer","seller","qty","rate","amount","time"],transactions=[[contract,99,1,2,10,20,200,""]])).encode()
            key = (f"source-{i}",hashlib.sha256(a).hexdigest())
            peer = ("id-source",hashlib.sha256(b).hexdigest())
            raw.update({key:a,peer:b})
            registry[key] = dict(origin=f"origin-{i}",kind="dual-contract",peer=peer,identities=[(99,"ABC",day)],authorized=True,namespace="nepse-security-id",format="csv",normalized_sha256=key[1])
            registry[peer] = dict(origin="id-origin",kind="contract-id-source",authorized=True,namespace="nepse-security-id",date=day)
            rows.append(dict(sid=99,symbol="ABC",date=day,provider=key[0],sha256=key[1]))
        self.assertEqual(promotion_candidates(rows,registry,raw),{99:"ABC"})
        from research_broker_mapping import provenance_broker_flows
        days=["2026-11-20","2026-11-23","2026-11-24"]
        sessions={}
        for day in days:
            sessions[day]=json.dumps(dict(date=day,columns=["contractId","stockId","buyer","seller","qty","rate","amount","time"],transactions=[[int(day.replace("-","")+"0001"),99,1,2,10,20,200,""]],totalTrades=1,totalQty=10,totalAmount=200)).encode()
        result=provenance_broker_flows(rows,registry,raw,days,sessions,confirmed_complete=True)
        self.assertEqual(result["status"],"research-reconciled")
        self.assertEqual(result["flows"][0]["net_quantity"],30)
        self.assertTrue(all(r["contract_coverage"]==1 for r in result["coverage"]))
        self.assertEqual(result["signals"],[])
        first = registry[next(iter(registry))]
        peer_key = tuple(first["peer"])
        for altered in (dict(registry[peer_key],authorized=False),dict(registry[peer_key],origin=first["origin"]),dict(registry[peer_key],date="2026-01-01")):
            with self.assertRaises(ValueError):
                promotion_candidates(rows,dict(registry, **{}) | {peer_key:altered},raw)
        with self.assertRaises(ValueError):
            promotion_candidates(rows,registry | {next(iter(registry)):dict(first,normalized_sha256="0"*64)},raw)
        second_key = (rows[1]["provider"],rows[1]["sha256"])
        self.assertEqual(promotion_candidates(rows,registry | {second_key:dict(registry[second_key],origin=first["origin"])},raw),{})
        for altered in (dict(registry[peer_key],namespace="vendor-local"),dict(registry[peer_key],origin=" ID-Origin ")):
            with self.assertRaises(ValueError):
                promotion_candidates(rows,registry | {peer_key:altered},raw)
        extra = ("id-source","f"*64)
        with self.assertRaises(ValueError):
            promotion_candidates(rows,registry | {extra:dict(registry[peer_key],origin="different-origin")},raw)
        broken = dict(raw)
        broken.pop(tuple(registry[next(iter(registry))]["peer"]))
        with self.assertRaises(ValueError):
            promotion_candidates(rows,registry,broken)

    def test_parquet_gate(self):
        import io
        import pyarrow as pa
        import pyarrow.parquet as pq
        from recover_floorsheet import parquet_csv
        day = "2026-11-20"
        contract = 202611200001
        buf = io.BytesIO()
        pq.write_table(pa.table(dict(business_date=[day],contract_id=[contract],stock_symbol=["ABC"],buyer_member_id=[1],seller_member_id=[2],contract_quantity=[10],contract_rate=[20],contract_amount=[200])),buf)
        a = buf.getvalue()
        normalized = parquet_csv(a,day)
        self.assertEqual(normalized,parquet_csv(a,day))
        b = json.dumps(dict(date=day,columns=["contractId","stockId","buyer","seller","qty","rate","amount","time"],transactions=[[contract,99,1,2,10,20,200,""]])).encode()
        key, peer = ("parquet",hashlib.sha256(a).hexdigest()),("id-source",hashlib.sha256(b).hexdigest())
        row = dict(sid=99,symbol="ABC",date=day,provider=key[0],sha256=key[1])
        registry = {key:dict(origin="a",kind="dual-contract",peer=peer,identities=[(99,"ABC",day)],authorized=True,namespace="nepse-security-id",format="ankit-parquet",normalized_sha256=hashlib.sha256(normalized).hexdigest()),peer:dict(origin="b",kind="contract-id-source",authorized=True,namespace="nepse-security-id",date=day)}
        raw = {key:a,peer:b}
        self.assertEqual(promotion_candidates([row],registry,raw),{})
        with self.assertRaises(ValueError):
            promotion_candidates([row],registry | {key:dict(registry[key],normalized_sha256="0"*64)},raw)

    def test_gate(self):
        a = dict(sid=99,symbol="ABC",date="2026-11-20",provider="a",sha256=hashlib.sha256(b"a").hexdigest())
        b = dict(a,date="2026-11-30",provider="b",sha256=hashlib.sha256(b"b").hexdigest())
        ka, kb = ("a",a["sha256"]), ("b",b["sha256"])
        registry = {ka:dict(origin="origin-a",identities=[(99,"ABC",a["date"])]),kb:dict(origin="origin-b",identities=[(99,"ABC",b["date"])])}
        raw = {ka:b"a",kb:b"b"}
        self.assertEqual(promotion_candidates([a,b],registry,raw),{})
        self.assertEqual(promotion_candidates([a,b],{},raw),{})
        self.assertEqual(promotion_candidates([a,b],{ka:dict(registry[ka],origin="same"),kb:dict(registry[kb],origin="same")},raw),{})
        for forged in (dict(b,symbol="XYZ"),dict(b,date=a["date"]),dict(b,sid=100)):
            with self.assertRaises(ValueError):
                promotion_candidates([a,forged],registry,raw)
        self.assertEqual(promotion_candidates([a,a],registry,raw),{})
        for evidence in ({}, {ka:b"tampered",kb:b"b"}):
            with self.assertRaises(ValueError):
                promotion_candidates([a,b],registry,evidence)
        with self.assertRaises(ValueError):
            promotion_candidates([dict(a,sha256="bad")],registry,raw)


def normalize_zeutonx(raw, day):
    import gzip, csv, io
    from decimal import Decimal
    source = csv.DictReader(io.StringIO(gzip.decompress(raw).decode("utf-8-sig")))
    required = ["date","symbol","contract_no","trade_seq","buyer_broker","seller_broker","quantity","rate","amount"]
    if source.fieldnames != required:
        raise ValueError("Unexpected Zeutonx schema")
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["date","sn","contract_no","stock_symbol","buyer","seller","quantity","rate","amount"])
    seen = set()
    for row in source:
        key = row["contract_no"]
        if row["date"] != day or not key.isdigit() or not key.startswith(day.replace("-","")) or key in seen:
            raise ValueError("Invalid or duplicate contract")
        seen.add(key)
        if not re.fullmatch(r"[A-Z0-9]+(?:[0-9]{2}/[0-9]{2})?",row["symbol"]):
            raise ValueError("Invalid symbol")
        for k in ("buyer_broker","seller_broker","quantity","rate","amount"):
            n = Decimal(row[k])
            if not n.is_finite() or n <= 0:
                raise ValueError("Invalid numeric value")
        writer.writerow([day,row["trade_seq"],key,row["symbol"],row["buyer_broker"],row["seller_broker"],row["quantity"],row["rate"],row["amount"]])
    if not seen:
        raise ValueError("Empty archive")
    return out.getvalue()

class ZeutonxTests(unittest.TestCase):
    def test_normalization(self):
        import gzip
        from test_security_mapping import match
        day = "2026-11-24"
        header = "date,symbol,contract_no,trade_seq,buyer_broker,seller_broker,quantity,rate,amount\n"
        row = day+",ABC,202611240001,1,1,2,10,20,200\n"
        data = dict(date=day,columns=["contractId","stockId","buyer","seller","qty","rate","amount","time"],transactions=[[202611240001,99,1,2,10,20,200,""]])
        self.assertEqual(match(normalize_zeutonx(gzip.compress((header+row).encode()),day),json.dumps(data),day),{99:{"ABC":1}})
        for symbol in ("MND84/85","GBILD84/85","NICAD85/86","NIFRAUR85/86","NMBUR93/94"):
            self.assertEqual(match(normalize_zeutonx(gzip.compress((header+row.replace("ABC",symbol)).encode()),day),json.dumps(data),day),{99:{symbol:1}})
        for symbol in ("ABC/DEF","ABC/85","ABC84/85/86"):
            with self.assertRaises(ValueError):
                normalize_zeutonx(gzip.compress((header+row.replace("ABC",symbol)).encode()),day)
        with self.assertRaises(ValueError):
            normalize_zeutonx(gzip.compress((header+row+row).encode()),day)
        with self.assertRaises(ValueError):
            normalize_zeutonx(gzip.compress((header+row).encode()),"2026-11-25")


def normalize_security_reference(raw):
    """Normalize documented NEPSE Client id/symbol schema, not a live verified response."""
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate reference key")
            result[key] = value
        return result
    if not isinstance(raw, bytes):
        raise ValueError("Reference evidence must be raw bytes")
    def reject_constant(value):
        raise ValueError("Non-finite JSON constant")
    rows = json.loads(raw, object_pairs_hook=unique, parse_constant=reject_constant)
    if not isinstance(rows, list) or not rows:
        raise ValueError("Invalid reference list")
    result, symbols = {}, set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Invalid reference row")
        sid, symbol = row.get("id"), row.get("symbol")
        if type(sid) is not int or sid <= 0 or not isinstance(symbol,str) or not re.fullmatch(r"[A-Z0-9]+(?:[0-9]{2}/[0-9]{2})?",symbol):
            raise ValueError("Invalid reference identity")
        if sid in result or symbol in symbols:
            raise ValueError("Duplicate reference identity")
        result[sid] = symbol
        symbols.add(symbol)
    return result

def verify_reference_identity(raw, expected_digest, sid, symbol):
    if not isinstance(raw, bytes) or not isinstance(expected_digest, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_digest):
        raise ValueError("Invalid reference evidence")
    if not hmac.compare_digest(hashlib.sha256(raw).hexdigest(), expected_digest):
        raise ValueError("Reference digest mismatch")
    if type(sid) is not int or normalize_security_reference(raw).get(sid) != symbol or not isinstance(symbol, str):
        raise ValueError("Reference identity mismatch")
    return True

class ReferenceTests(unittest.TestCase):
    def test_reference_binding(self):
        raw = b'[{"id":99,"symbol":"ABC"}]'
        digest = hashlib.sha256(raw).hexdigest()
        self.assertTrue(verify_reference_identity(raw,digest,99,"ABC"))
        for args in ((raw,digest,100,"ABC"),(raw,digest,99,"XYZ"),(raw+b" ",digest,99,"ABC")):
            with self.assertRaises(ValueError):
                verify_reference_identity(*args)
        with self.assertRaises(ValueError):
            normalize_security_reference(b'[{"id":99,"symbol":"ABC","extra":NaN}]')

    def test_reference_gate(self):
        raw = b'[{"id":99,"symbol":"ABC"}]'
        digest = hashlib.sha256(raw).hexdigest()
        key = ("reference",digest)
        row = dict(sid=99,symbol="ABC",date="2026-11-20",provider="reference",sha256=digest)
        entry = dict(origin="reference",kind="security-reference",authorized=True,namespace="nepse-security-id",identities=[(99,"ABC",row["date"])])
        self.assertEqual(promotion_candidates([row],{key:entry},{key:raw}),{})
        for altered in (dict(entry,authorized=False),dict(entry,namespace="sharesansar-company-id"),dict(entry,origin=" Reference ")):
            with self.assertRaises(ValueError):
                promotion_candidates([row],{key:altered},{key:raw})
        forged = dict(row,symbol="XYZ")
        with self.assertRaises(ValueError):
            promotion_candidates([forged],{key:dict(entry,identities=[(99,"XYZ",row["date"])])},{key:raw})
    def test_reference_conflict_blocks_promotion(self):
        a = dict(sid=99,symbol="ABC",date="2026-11-20",provider="a",sha256=hashlib.sha256(b"a").hexdigest())
        b = dict(a,date="2026-11-30",provider="b",sha256=hashlib.sha256(b"b").hexdigest())
        raw_ref = b'[{"id":99,"symbol":"XYZ"}]'
        ref = dict(a,provider="ref",symbol="XYZ",sha256=hashlib.sha256(raw_ref).hexdigest())
        rows = [a,b,ref]
        keys = [(r["provider"],r["sha256"]) for r in rows]
        registry = {k:dict(origin=r["provider"],identities=[(r["sid"],r["symbol"],r["date"])]) for k,r in zip(keys,rows)}
        registry[keys[2]].update(kind="security-reference",authorized=True,namespace="nepse-security-id")
        raw = dict(zip(keys,[b"a",b"b",raw_ref]))
        self.assertEqual(promotion_candidates([a,b],registry,raw),{})
        self.assertEqual(promotion_candidates(rows,registry,raw),{})
    def test_reference_valid(self):
        self.assertEqual(normalize_security_reference(b'[{"id":99,"symbol":"ABC84/85"}]'),{99:"ABC84/85"})
    def test_reference_rejects(self):
        for raw in (b'[]',b'{}',b'[{"id":true,"symbol":"ABC"}]',b'[{"id":99,"id":100,"symbol":"ABC"}]',b'[{"id":99,"symbol":"ABC"},{"id":99,"symbol":"XYZ"}]',b'[{"id":99,"symbol":"ABC"},{"id":100,"symbol":"ABC"}]',b'[{"id":99,"symbol":"A/B"}]'):
            with self.assertRaises(ValueError):
                normalize_security_reference(raw)

def verify_normalized_manifest(data):
    from datetime import date
    if data.get("scope") != "research-only" or data.get("officially_verified") is not False or data.get("promotion_eligible") is not False:
        raise ValueError("Invalid normalized evidence scope")
    seen, identities = set(), {}
    for row in data["sessions"]:
        day = row["date"]
        if date.fromisoformat(day).isoformat() != day or day in seen:
            raise ValueError("Duplicate or invalid session")
        seen.add(day)
        if type(row["bytes"]) is not int or row["bytes"] <= 0 or not re.fullmatch(r"[0-9a-f]{40}",row["revision"]):
            raise ValueError("Invalid archive metadata")
        for field in ("raw_sha256","peer_sha256","normalized_sha256"):
            if not re.fullmatch(r"[0-9a-f]{64}",row[field]):
                raise ValueError("Invalid archive digest")
        counts = row["target_counts"]
        if set(counts) != {"579","609","2827"} or any(type(v) is not int or v < 0 for v in counts.values()):
            raise ValueError("Invalid target counts")
        matched = set()
        for m in row["matches"]:
            sid, symbol, count = m["sid"],m["symbol"],m["count"]
            if type(sid) is not int or str(sid) not in counts or sid in matched or type(count) is not int or not 0 < count <= counts[str(sid)] or not re.fullmatch(r"[A-Z0-9]+(?:[0-9]{2}/[0-9]{2})?",symbol):
                raise ValueError("Invalid historical identity")
            if sid in identities and identities[sid] != symbol:
                raise ValueError("Conflicting historical identity")
            matched.add(sid)
            identities[sid] = symbol
    return identities

class NormalizedManifestTests(unittest.TestCase):
    def test_committed_normalized_manifest(self):
        from pathlib import Path
        data = json.loads(Path(__file__).with_name("ankit-normalized-evidence.json").read_bytes())
        self.assertEqual(len(data["sessions"]),9)
        self.assertEqual(verify_normalized_manifest(data),{579:"JBBLPO",609:"MDBPO"})
        import copy
        for field,value in (("normalized_sha256","bad"),("bytes",0),("date","invalid")):
            bad = copy.deepcopy(data)
            bad["sessions"][0][field] = value
            with self.assertRaises(ValueError):
                verify_normalized_manifest(bad)

def verify_reproducibility_report(report, baseline):
    verify_normalized_manifest(baseline)
    if report.get("scope") != "research-only" or report.get("officially_verified") is not False or report.get("promotion_eligible") is not False:
        raise ValueError("Invalid reproducibility scope")
    if report.get("baseline_commit") != "19346963104553a4f87dcde01dd0ee848be01518" or report.get("workflow") != 287 or report.get("run_id") != 47070067500:
        raise ValueError("Unexpected report provenance")
    expected = {r["date"] for r in baseline["sessions"]}
    dates = [r["date"] for r in report["sessions"]]
    if len(dates) != len(expected) or set(dates) != expected or any(r.get("raw_peer_normalized_hashes_match") is not True for r in report["sessions"]):
        raise ValueError("Incomplete reproducibility coverage")
    def identity(r):
        if type(r["sid"]) is not int or type(r["count"]) is not int:
            raise ValueError("Invalid identity types")
        return r["date"],r["sid"],r["symbol"],r["count"]
    actual = sorted(identity(r) for r in report["matches"])
    recorded = sorted(identity(dict(m,date=s["date"])) for s in baseline["sessions"] for m in s["matches"])
    if actual != recorded:
        raise ValueError("Reproducibility identity mismatch")
    return len(dates)

class ReproducibilityReportTests(unittest.TestCase):
    def test_committed_report(self):
        from pathlib import Path
        import copy
        root = Path(__file__).parent
        report = json.loads((root/"ankit-reproducibility-results.json").read_bytes())
        baseline = json.loads((root/"ankit-normalized-evidence.json").read_bytes())
        self.assertEqual(verify_reproducibility_report(report,baseline),9)
        for field,value in (("promotion_eligible",True),("run_id",0),("sessions",report["sessions"][:-1]),("matches",[])):
            bad = copy.deepcopy(report)
            bad[field] = value
            with self.assertRaises(ValueError):
                verify_reproducibility_report(bad,baseline)
        bad = copy.deepcopy(report)
        bad["sessions"][0]["raw_peer_normalized_hashes_match"] = False
        with self.assertRaises(ValueError):
            verify_reproducibility_report(bad,baseline)

def verify_pinned_report(report, earlier, baseline):
    verify_reproducibility_report(earlier,baseline)
    if report.get("workflow") != 288 or report.get("run_id") != 47070202565 or report.get("probe_commit") != "37adca4a1ab4e69ec352a7bfc7264a6b780a0a45":
        raise ValueError("Unexpected pinned probe provenance")
    if report.get("baseline_commit") != earlier["baseline_commit"] or report.get("scope") != "research-only" or report.get("officially_verified") is not False or report.get("promotion_eligible") is not False:
        raise ValueError("Invalid pinned report scope")
    dates = [r["date"] for r in report["sessions"]]
    expected = {r["date"] for r in earlier["sessions"]}
    if len(dates) != len(expected) or set(dates) != expected or any(r.get("hashes_and_identities_reproduced") is not True for r in report["sessions"]):
        raise ValueError("Pinned report coverage mismatch")
    def identity(r):
        if type(r["sid"]) is not int or type(r["count"]) is not int:
            raise ValueError("Invalid identity types")
        return r["date"],r["sid"],r["symbol"],r["count"]
    if sorted(map(identity,report["matches"])) != sorted(map(identity,earlier["matches"])):
        raise ValueError("Pinned report identity mismatch")
    return len(dates)

class PinnedReportTests(unittest.TestCase):
    def test_pinned_report_consistency(self):
        from pathlib import Path
        import copy
        root = Path(__file__).parent
        report, earlier, baseline = [json.loads((root/name).read_bytes()) for name in ("ankit-pinned-reproducibility.json","ankit-reproducibility-results.json","ankit-normalized-evidence.json")]
        self.assertEqual(verify_pinned_report(report,earlier,baseline),9)
        for field,value in (("probe_commit","0"*40),("promotion_eligible",True),("sessions",report["sessions"][:-1]),("matches",[])):
            bad = copy.deepcopy(report)
            bad[field] = value
            with self.assertRaises(ValueError):
                verify_pinned_report(bad,earlier,baseline)
        bad = copy.deepcopy(report)
        bad["matches"][0]["symbol"] = "XYZ"
        with self.assertRaises(ValueError):
            verify_pinned_report(bad,earlier,baseline)

def verify_securitylist_report(report, baseline):
    verify_normalized_manifest(baseline)
    expected = dict(scope="research-only",officially_verified=False,promotion_eligible=False,workflow=298,run_id=47080562191,job_id=144163079612,probe_commit="8527033618ffa115ea76f9c75120ccc0f7a10731",python_tests_passed=94,unresolved=[2827])
    if any(type(report.get(k)) is not type(v) or report.get(k) != v for k,v in expected.items()):
        raise ValueError("Invalid SecurityList provenance")
    probes = report["probes"]
    urls = {"https://nepseapi.surajrimal.dev/SecurityList":522,"https://www.nepalstock.com.np/api/nots/security?nonDelisted=true":401}
    if len(probes) != 2 or {p["url"]:p["http_status"] for p in probes} != urls or any(p["raw_sha256"] is not None or type(p["records_retrieved"]) is not int or p["records_retrieved"] != 0 for p in probes):
        raise ValueError("Invalid failed reference evidence")
    matches = [dict(m,date=s["date"]) for s in baseline["sessions"] for m in s["matches"]]
    if report["historical_matches"] != matches:
        raise ValueError("Historical evidence mismatch")
    return len(matches)

def quarantine_security_rows(rows, approved):
    """Research partition only; approved is an externally verified ID map."""
    from decimal import Decimal
    accepted, quarantined = [], []
    total = Decimal(0)
    excluded = Decimal(0)
    for row in rows:
        sid = row["sid"]
        amount = Decimal(str(row["amount"]))
        if not amount.is_finite() or amount <= 0:
            raise ValueError("Invalid turnover")
        total += amount
        if type(sid) is not int or sid not in approved or sid == 2827:
            quarantined.append(dict(row))
            excluded += amount
        else:
            accepted.append(dict(row,symbol=approved[sid]))
    return accepted,quarantined,dict(total_rows=len(accepted)+len(quarantined),excluded_rows=len(quarantined),total_turnover=str(total),excluded_turnover=str(excluded),excluded_turnover_fraction=str(excluded/total) if total else None)

class SecurityListQuarantineTests(unittest.TestCase):
    def test_report(self):
        from pathlib import Path
        import copy
        root = Path(__file__).parent
        report, baseline = [json.loads((root/n).read_bytes()) for n in ("securitylist-probe-results.json","ankit-normalized-evidence.json")]
        self.assertEqual(verify_securitylist_report(report,baseline),2)
        for field,value in (("promotion_eligible",True),("unresolved",[]),("historical_matches",[])):
            bad = dict(report,**{field:value})
            with self.assertRaises(ValueError):
                verify_securitylist_report(bad,baseline)
        bad = copy.deepcopy(report)
        bad["probes"][0]["raw_sha256"] = "0"*64
        with self.assertRaises(ValueError):
            verify_securitylist_report(bad,baseline)

    def test_quarantine(self):
        rows = [dict(sid=99,amount=90),dict(sid=2827,amount=10),dict(sid=100,amount=100)]
        good,bad,coverage = quarantine_security_rows(rows,{99:"ABC",2827:"UNVERIFIED"})
        self.assertEqual([r["symbol"] for r in good],["ABC"])
        self.assertEqual([r["sid"] for r in bad],[2827,100])
        self.assertEqual(coverage["excluded_turnover_fraction"],"0.55")
        self.assertIsNone(quarantine_security_rows([], {})[2]["excluded_turnover_fraction"])

class RecoveryIdentityTests(unittest.TestCase):
    def test_reconciled_explicit_ids(self):
        from recover_floorsheet import normalize, explicit_ids, attach_explicit_ids, validated_superset
        import csv
        day="2026-11-30"
        raw=b"date,contract_no,stock_symbol,buyer,seller,quantity,rate,amount,security_id\n2026-11-30,202611301,ABC,1,2,10,100,1000,2827\n"
        rows=normalize(raw,day)
        ids=explicit_ids(raw,day)
        self.assertEqual(ids,{"202611301":"2827"})
        buf=attach_explicit_ids(validated_superset(rows,rows,day,1000),ids)
        self.assertEqual(next(csv.DictReader(buf))["security_id"],"2827")
        with self.assertRaises(ValueError):
            attach_explicit_ids(validated_superset(rows,rows,day,1000),ids,{"202611301":"99"})
        with self.assertRaises(ValueError):
            explicit_ids(raw.replace(b",2827",b",-1"),day)

if __name__ == "__main__":
    unittest.main()
