import unittest
from full_market import extra,rank
class ScannerTest(unittest.TestCase):
    def test_indicators_and_future_exclusion(self):
        from datetime import date,timedelta
        rows=[dict(published_date=str(date(2026,1,1)+timedelta(days=i)),open=str(100+i),high=str(101+i),low=str(99+i),close=str(100+i),traded_quantity="100") for i in range(60)]
        cutoff=rows[55]["published_date"]
        t=extra(rows,cutoff)
        self.assertEqual(t,extra(rows[:56],cutoff))
        self.assertEqual(t["relative_volume"],1)
        self.assertEqual(t["support"],134)
        self.assertEqual(t["resistance"],155)
        self.assertGreater(t["ema20"],t["ema50"])
    def test_conflict_zero(self):
        t=dict(ema20=2,ema50=1,relative_volume=2,close=3,resistance=2,support=1)
        self.assertEqual(rank(dict(research_bias="bullish research",conflict=True),t)["score"],0)
        self.assertEqual(rank(dict(research_bias="bullish research",conflict=False),t)["score"],100)
if __name__=="__main__": unittest.main()
