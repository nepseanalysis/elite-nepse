import unittest,json
from yonepse_probe import audit, quarantine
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

    def test_quarantine(self):
        d=self.fixture()
        d["transactions"].append([20261202002,2827,1,2,5,100,500,"14:01:00"])
        d.update(totalTrades=2,totalQty=15,totalAmount=1500)
        raw=json.dumps(d).encode()
        rows,report=quarantine(raw,d["date"],{131:"NABIL"})
        self.assertEqual([r["stock_symbol"] for r in rows],["NABIL"])
        self.assertEqual(report["quarantined"],[dict(security_id=2827,contracts=1,quantity=5,turnover="500")])
        self.assertEqual(report["contract_coverage"],0.5)
        self.assertEqual(report["signals"],[])
        self.assertFalse(report["signal_eligible"])
        self.assertEqual(quarantine(raw,d["date"],{})[0],[])
        for mapping in ({True:"ABC"},{131:"ABC",2827:"ABC"},{131:"?"}):
            with self.assertRaises(ValueError): quarantine(raw,d["date"],mapping)
