import unittest,tempfile,pathlib
from v12_broker_flow import analyze
from v12_fetch_broker_summary import aggregate

class BrokerAggregationTests(unittest.TestCase):
    def test_cached_matches_raw(self):
        with tempfile.TemporaryDirectory() as tmp:
            files=[]
            for i in range(1,6):
                day=f"2026-01-{i:02d}"
                path=pathlib.Path(tmp)/f"{day}.csv"
                path.write_text(f"date,contract_no,stock_symbol,buyer,seller,quantity,rate\n{day},{i},TEST,58,42,{i*10},100.25\n")
                files.append((day,path))
            daily={d:analyze([(d,p)])["windows"][1]["flows"] for d,p in files}
            actual=aggregate(daily)
            self.assertEqual(actual["windows"],analyze(files)["windows"])
            self.assertFalse(actual["verified"])
            self.assertNotIn(10,actual["windows"])
    def test_empty_coverage(self):
        self.assertEqual(aggregate({})["windows"],{})
