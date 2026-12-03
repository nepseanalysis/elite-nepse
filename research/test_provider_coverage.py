import unittest
from provider_coverage import missing_sessions

class CoverageTests(unittest.TestCase):
    days=["2026-11-30","2026-12-01","2026-12-02"]
    def test_outage(self):
        self.assertIsNone(missing_sessions(self.days,{"error":"offline"}))
    def test_nested(self):
        groups={"archive":{"required_files":["archive/floorsheet/2026-11-30.csv.gz","archive/floorsheet/2026-12-01/part.parquet"]}}
        self.assertEqual(missing_sessions(self.days,groups),["2026-12-02"])
    def test_non_floorsheet(self):
        self.assertEqual(missing_sessions(self.days,{"bars":{"required_files":["bars/2026-11-30.csv"]}}),self.days)
    def test_empty(self):
        self.assertEqual(missing_sessions(self.days,{}),self.days)
