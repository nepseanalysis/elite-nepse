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
class TechnicalBacktestTests(unittest.TestCase):
    def prices(self,n=40,direction=0):
        return [{"date":str(date(2025,1,1)+timedelta(days=i)),"ltp":100+direction*i,"open":100+direction*i,"high":100+direction*i,"low":100+direction*i} for i in range(n)]
    def test_flat_indicators(self):
        from v12_technical_features import indicators
        x=indicators(self.prices())
        self.assertEqual(x["rsi14"],50)
        self.assertEqual(x["macd"],0)
        self.assertEqual(x["bollinger_upper"],100)
    def test_directional_rsi(self):
        from v12_technical_features import indicators
        self.assertEqual(indicators(self.prices(direction=1))["rsi14"],100)
        self.assertEqual(indicators(self.prices(direction=-1))["rsi14"],0)
    def test_short_history(self):
        from v12_technical_features import indicators
        self.assertIsNone(indicators(self.prices(20)))
    def test_next_open_target(self):
        from v12_event_backtest import backtest
        rows=self.prices(7);rows[1].update(open=110,high=116,low=110,ltp=115)
        x=backtest(rows,{rows[0]["date"]:"BUY_RESEARCH"},fee=0)
        self.assertEqual(x["trades"][0]["entry_date"],rows[1]["date"])
        self.assertAlmostEqual(x["mean_return"],.05)
    def test_ambiguous_bar_stop_first(self):
        from v12_event_backtest import backtest
        rows=self.prices(7);rows[1].update(high=110,low=90)
        x=backtest(rows,{rows[0]["date"]:"BUY_RESEARCH"},fee=0)
        self.assertEqual(x["trades"][0]["reason"],"stop")
        self.assertAlmostEqual(x["mean_return"],-.03)
    def test_no_signals(self):
        from v12_event_backtest import backtest
        self.assertIsNone(backtest(self.prices(),{})["win_rate"])
if __name__=="__main__": unittest.main()
