import unittest
from decimal import Decimal
from datetime import date,timedelta
from v12_trade_planner import plan
from v12_market_regime import classify
from v12_smart_money import screen
from v12_research_report import report
class Tests(unittest.TestCase):
    def test_basic(self):
        r=plan(100000,1,500,480,5)
        self.assertEqual(r["quantity"],50)
        self.assertEqual(Decimal(r["estimated_profit"]),1250)
    def test_costs(self):
        r=plan(100000,1,500,480,5,.5,.5,7.5,25,.2)
        self.assertLessEqual(Decimal(r["estimated_loss"]),1000)
        self.assertLessEqual(Decimal(r["capital_used"]),100000)
    def test_no_affordable_shares(self):
        self.assertEqual(plan(100,1,500,480,5)["quantity"],0)
    def test_invalid_stop(self):
        with self.assertRaises(ValueError): plan(100000,1,500,510,5)
    def test_unverified(self):
        self.assertEqual(screen([],{},verified=False)["status"],"NO TRADE")
        self.assertFalse(report({"verified":True})["verified"])
    def test_regimes(self):
        for direction,expected in [(1,"BULLISH"),(-1,"BEARISH"),(0,"SIDEWAYS_OR_MIXED")]:
            rows=[{"date":str(date(2025,1,1)+timedelta(days=i)),"ltp":100+direction*i} for i in range(60)]
            self.assertEqual(classify(rows)["regime"],expected)
        self.assertEqual(classify([])["regime"],"UNKNOWN")
    def test_malformed_regime_dates(self):
        self.assertEqual(classify([{"ltp":100}]*60)["regime"],"UNKNOWN")
        self.assertEqual(classify([{"date":"invalid","ltp":100}]*60)["regime"],"UNKNOWN")
    def test_duplicate_regime_dates(self):
        self.assertEqual(classify([{"date":"2025-01-01","ltp":100}]*60)["regime"],"UNKNOWN")
    def test_scanner_malformed_dates(self):
        self.assertEqual(screen([{"ltp":100}]*21,{},verified=True)["status"],"NO TRADE")
    def test_scanner_broker_days(self):
        rows=[{"date":str(date(2025,1,1)+timedelta(days=i)),"ltp":100+i/10,"qty":100} for i in range(21)]
        flows={"dates":[r["date"] for r in rows[-3:]],"flows":[{"symbol":"TEST","broker":"1","buy_qty":100,"sell_qty":0,"net_qty":100,"net_buy_days":4,"net_sell_days":0},{"symbol":"TEST","broker":"2","buy_qty":0,"sell_qty":100,"net_qty":-100,"net_buy_days":0,"net_sell_days":2}]}
        self.assertEqual(screen(rows,flows,verified=True)["reason"],"Invalid or mismatched input")
    def test_broker_strategy_gate(self):
        from v12_broker_strategy import evaluate
        r=evaluate({"TEST":[]},{"verified":True,"windows":{"3":{"dates":["2026-01-01","2026-01-02","2026-01-03"],"flows":[{"symbol":"TEST"}]}}})
        self.assertFalse(r["verified"])
        self.assertEqual(r["results"][0]["status"],"NO TRADE")
    def test_broker_strategy_missing_coverage(self):
        from v12_broker_strategy import evaluate
        self.assertEqual(evaluate({"TEST":[]},{})["results"][0]["reason"],"Missing three-session broker coverage")
class BrokerPressureTests(unittest.TestCase):
    def fixture(self):
        return {"dates":["2026-11-26","2026-11-27","2026-12-01"],"flows":[
            {"symbol":"TEST","broker":"1","buy_qty":80,"sell_qty":20,"net_qty":60,"net_buy_days":2,"net_sell_days":1},
            {"symbol":"TEST","broker":"2","buy_qty":20,"sell_qty":80,"net_qty":-60,"net_buy_days":1,"net_sell_days":2}]}
    def test_balanced_pressure(self):
        from v12_broker_pressure import pressure
        r=pressure(self.fixture())
        self.assertFalse(r["verified"])
        x=r["results"][0]
        self.assertAlmostEqual(x["persistent_buy_share"],.6)
        self.assertAlmostEqual(x["persistent_sell_share"],.6)
        self.assertEqual(x["status"],"NO TRADE")
    def test_duplicate_broker(self):
        from v12_broker_pressure import pressure
        w=self.fixture();w["flows"].append(w["flows"][0])
        with self.assertRaises(ValueError): pressure(w)
    def test_unbalanced_volume(self):
        from v12_broker_pressure import pressure
        w=self.fixture();w["flows"].pop()
        with self.assertRaises(ValueError): pressure(w)
    def test_impossible_days(self):
        from v12_broker_pressure import pressure
        w=self.fixture();w["flows"][0]["net_buy_days"]=4
        with self.assertRaises(ValueError): pressure(w)
if __name__=="__main__": unittest.main()
