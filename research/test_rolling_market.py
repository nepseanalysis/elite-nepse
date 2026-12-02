import unittest
from datetime import datetime
from rolling_market import select_sessions,audit
class RollingTests(unittest.TestCase):
    def test_cutoff(self):
        rows=[dict(published_date="2026-11-"+str(d),close="100") for d in (24,25,26,27)]
        self.assertEqual(select_sessions(rows,datetime(2026,11,27,15)),["2026-11-24","2026-11-25","2026-11-26"])
        self.assertEqual(select_sessions(rows,datetime(2026,11,27,16)),["2026-11-25","2026-11-26","2026-11-27"])
        with self.assertRaises(ValueError): select_sessions(rows,datetime(2026,12,5,16))
    def test_wrong_contract(self):
        raw=b"date,contract_no,quantity,amount\n2026-11-27,20261126001,1,100\n"
        with self.assertRaises(ValueError): audit(raw,"2026-11-27",len(raw),set())
    def test_size(self):
        with self.assertRaises(ValueError): audit(b"x","2026-11-27",2,set())
    def test_benchmark_count_gate(self):
        from rolling_market import benchmark_count
        day="2026-11-30"
        record=dict(independently_verified=True,source="synthetic test source",contract_count=2,turnover="1000.00")
        self.assertEqual(benchmark_count(day,"1000",{day:record}),2)
        for bad in ({}, {day:{**record,"independently_verified":False}}, {day:{**record,"contract_count":True}}, {day:{**record,"turnover":"1000.01"}}, {day:{**record,"source":""}}):
            with self.assertRaises(ValueError):
                benchmark_count(day,"1000",bad)
