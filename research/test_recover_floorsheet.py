import unittest,json
from recover_floorsheet import normalize,reconcile,secondary
from broker_intelligence import aggregate
D="2026-11-30"
H="date,contract_no,stock_symbol,buyer,seller,quantity,rate,amount\n"
R=D+",20261130001,ABC,1,2,10,100,1000\n"
class RecoveryTests(unittest.TestCase):
    def test_reconcile(self):
        a=normalize((H+R).encode(),D)
        b=normalize((H+R.replace(D,"2026-12-01")).encode(),D,True)
        self.assertEqual(len(list(reconcile(a,b,D))),2)
    def test_duplicate(self):
        with self.assertRaises(ValueError): normalize((H+R+R).encode(),D)
    def test_amount(self):
        with self.assertRaises(ValueError): normalize((H+R.replace(",1000",",999")).encode(),D)
    def test_date(self):
        with self.assertRaises(ValueError): normalize((H+R.replace(D,"2026-12-01")).encode(),D)
    def test_conflict(self):
        a=normalize((H+R).encode(),D)
        with self.assertRaises(ValueError): reconcile(a,{},D)
    def test_discovery(self):
        def read(url):
            return json.dumps({"siblings":[{"rfilename":"archive/"+D+".csv"}]}).encode() if "/api/" in url else (H+R).encode()
        self.assertEqual(secondary(read,D),(H+R).encode())
    def test_missing(self):
        with self.assertRaises(ValueError): secondary(lambda u:b'{"siblings":[]}',D)
    def test_compressed_csv(self):
        import gzip
        def read(url):
            return json.dumps({"siblings":[{"rfilename":"floorsheet/"+D+".csv.gz"}]}).encode() if "/api/" in url else gzip.compress((H+R).encode())
        self.assertEqual(secondary(read,D),(H+R).encode())
    def test_parquet_mapping(self):
        import io, pyarrow as pa, pyarrow.parquet as pq
        from recover_floorsheet import parquet_csv
        row=dict(business_date=D,contract_id="20261130001",stock_symbol="ABC",buyer_member_id=1,seller_member_id=2,contract_quantity=10,contract_rate=100,contract_amount=1000)
        buf=io.BytesIO(); pq.write_table(pa.Table.from_pylist([row]),buf)
        self.assertEqual(normalize(parquet_csv(buf.getvalue(),D),D),normalize((H+R).encode(),D))
    def test_parquet_wrong_date(self):
        import io, pyarrow as pa, pyarrow.parquet as pq
        from recover_floorsheet import parquet_csv
        row=dict(business_date="2026-12-01",contract_id="20261130001",stock_symbol="ABC",buyer_member_id=1,seller_member_id=2,contract_quantity=10,contract_rate=100,contract_amount=1000)
        buf=io.BytesIO(); pq.write_table(pa.Table.from_pylist([row]),buf)
        with self.assertRaises(ValueError): parquet_csv(buf.getvalue(),D)
    def test_superset(self):
        from recover_floorsheet import validated_superset
        a=normalize((H+R).encode(),D)
        b=normalize((H+R+R.replace("20261130001","20261130002")).encode(),D)
        self.assertEqual(len(list(validated_superset(a,b,D,"2000.01"))),3)
        with self.assertRaises(ValueError): validated_superset(a,b,D,"1999")
        with self.assertRaises(ValueError): validated_superset(b,a,D,"1000")
    def test_superset_conflict(self):
        from recover_floorsheet import validated_superset
        a=normalize((H+R).encode(),D)
        b=normalize((H+R.replace(",ABC,",",XYZ,")).encode(),D)
        with self.assertRaises(ValueError): validated_superset(a,b,D,"1000")

    def test_socrate_mapping(self):
        from recover_floorsheet import socrate_csv
        raw=b"transaction,symbol,buyer,seller,quantity,rate,amount,date\n2026113001000415,SBI,92,81,770.0,437.0,336490.0,2026-11-30\n"
        rows=normalize(socrate_csv(raw,D),D)
        self.assertEqual(rows["2026113001000415"][5],"770")
        for bad in (raw.replace(b"770.0",b"770.5"),raw.replace(b"2026-11-30",b"2026-12-01"),raw.replace(b"336490.0",b"1.0")):
            with self.assertRaises(ValueError): socrate_csv(bad,D)
    def test_socrate_fallback(self):
        from recover_floorsheet import socrate_csv
        raw=b"transaction,symbol,buyer,seller,quantity,rate,amount,date\n2026113001000415,SBI,92,81,770.0,437.0,336490.0,2026-11-30\n"
        def read(url):
            return raw if "socrateai-official" in url else b'{"siblings":[]}'
        self.assertEqual(secondary(read,D),socrate_csv(raw,D))

    def test_bad_contract_id(self):
        for key in ("20261130","20261130abc"):
            with self.assertRaises(ValueError):
                normalize((H+R.replace("20261130001",key)).encode(),D)

    def test_primary_evidence_on_outage(self):
        from recover_floorsheet import recover
        raw=(H+R).encode()
        def read(url):
            if url.startswith("https://primary/"): return raw
            raise OSError("offline")
        with self.assertRaisesRegex(ValueError, r'"gap": "50"'):
            recover(D,{D:{"size_bytes":len(raw)}},read,"https://primary/","1050")

    def test_authorized_csv_comparison(self):
        from recover_floorsheet import compare_authorized_csv
        primary=(H+R).encode()
        second=(H+R+R.replace("20261130001","20261130002")).encode()
        report=compare_authorized_csv(primary,second,D,"2000")
        self.assertEqual(report["status"],"reconciled")
        self.assertEqual(report["additional_ids"],["20261130002"])
        self.assertEqual(report["additional_turnover"],"1000")
        self.assertEqual(report["primary_gap"],"1000")
        self.assertFalse(report["officially_verified"])
        self.assertEqual(compare_authorized_csv(primary,second,D,"2001")["status"],"blocked")
        conflict=second.replace(b",ABC,",b",XYZ,")
        result=compare_authorized_csv(primary,conflict,D,"2000")
        self.assertEqual(result["status"],"blocked")
        self.assertEqual(result["conflict_ids"],["20261130001"])

    def test_offline_cli(self):
        import tempfile, io, contextlib
        from pathlib import Path
        from recover_floorsheet import main
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory)/"primary.csv"
            q=Path(directory)/"secondary.csv"
            p.write_text(H+R)
            q.write_text(H+R+R.replace("20261130001","20261130002"))
            args=["--primary",str(p),"--secondary",str(q),"--date",D,"--turnover","2000","--authorized"]
            output=io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(main(args),0)
            report=json.loads(output.getvalue())
            self.assertEqual(report["additional_turnover"],"1000")
            self.assertEqual(len(report["primary_sha256"]),64)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main([*args[:7],"2001","--authorized"]),2)
            with contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    main(args[:-1])
            q.write_text(H+R+R)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(args),2)

    def test_archive_session_selection(self):
        from recover_floorsheet import archive_session, candidate_labels
        raw=(H+R.replace(D,"2026-12-01")).encode()
        self.assertEqual(archive_session(raw),D)
        mixed=(H+R+R.replace("20261130001","20261201001")).encode()
        with self.assertRaisesRegex(ValueError,"mixed"):
            archive_session(mixed)
        self.assertEqual(candidate_labels(D,{"2026-12-02":{},"2026-11-29":{},D:{}}),
                         [D,"2026-11-29","2026-12-02"])

    def test_recovery_exact_completeness(self):
        from recover_floorsheet import recover
        primary=(H+R).encode()
        secondary_raw=(H+R+R.replace("20261130001","20261130002")).encode()
        def read(url):
            if url.startswith("https://primary/"): return primary
            if "/api/" in url:
                return json.dumps({"siblings":[{"rfilename":"archive/"+D+".csv"}]}).encode()
            return secondary_raw
        manifest={D:{"size_bytes":len(primary)}}
        buf,report=recover(D,manifest,read,"https://primary/","2000",2)
        self.assertEqual(len(list(buf)),3)
        self.assertEqual(report["added_contracts"],1)
        self.assertFalse(report["independently_verified"])
        for count,turnover in ((None,"2000"),(3,"2000"),(2,"2000.01")):
            with self.assertRaises(ValueError):
                recover(D,manifest,read,"https://primary/",turnover,count)

    def test_incomplete_provider_fallback(self):
        from recover_floorsheet import recover
        primary=(H+R).encode()
        complete=(H+R+R.replace("20261130001","20261130002")).encode()
        def read(url):
            if url.startswith("https://primary/"): return primary
            if "/api/" in url:
                return json.dumps({"siblings":[{"rfilename":"archive/"+D+".csv"}]}).encode()
            if "AnkitSanjyal" in url: return complete
            return primary
        buf,report=recover(D,{D:{"size_bytes":len(primary)}},read,"https://primary/","2000",2)
        self.assertEqual(report["unique_contracts"],2)
        self.assertEqual(len(list(buf)),3)
