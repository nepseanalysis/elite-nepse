import unittest,json
from yonepse_probe import audit
class AuditTests(unittest.TestCase):
    def fixture(self):
        return dict(date="2026-12-02",columns=["contractId","stockId","buyer","seller","qty","rate","amount","time"],transactions=[[20261202001,131,1,2,10,100,1000,"14:00:00"]],totalTrades=1,totalQty=10,totalAmount=1000)
    def check(self,d):
        return audit(json.dumps(d).encode(),"2026-12-02")
    def test_valid(self):
        self.assertEqual(self.check(self.fixture())["turnover"],"1000")
    def test_duplicate(self):
        d=self.fixture();d["transactions"]*=2
        with self.assertRaises(ValueError): self.check(d)
    def test_totals(self):
        d=self.fixture();d["totalAmount"]=1001
        with self.assertRaises(ValueError): self.check(d)
    def test_wrong_date(self):
        d=self.fixture();d["date"]="2026-12-01"
        with self.assertRaises(ValueError): self.check(d)
