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
