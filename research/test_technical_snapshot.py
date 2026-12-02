import unittest
from datetime import datetime,timedelta
from technical_snapshot import snapshot
class SnapshotTests(unittest.TestCase):
    def test_independent(self):
        now=datetime(2026,12,2,17)
        rows=[dict(date=(now.date()-timedelta(days=59-i)).isoformat(),ltp=100+i) for i in range(60)]
        result=snapshot(dict(rows=rows),{"MISSING":[]},now)
        self.assertEqual(result["as_of"],"2026-12-02")
        self.assertEqual(result["published_signals"],[])
        self.assertIn("error",result["stocks"][0])
        self.assertEqual(result["benchmark"]["rsi"],100)
    def test_unclosed(self):
        with self.assertRaises(ValueError): snapshot(dict(rows=[dict(date="2026-12-02")]),{},datetime(2026,12,2,12))
    def test_full_indicators(self):
        now=datetime(2026,12,2,17)
        b=[dict(date=(now.date()-timedelta(days=59-i)).isoformat(),ltp=100+i,high=101+i,low=99+i) for i in range(60)]
        rows=[dict(published_date=r["date"],close=r["ltp"],open=r["ltp"],high=r["high"],low=r["low"],traded_quantity=100) for r in b]
        result=snapshot(dict(rows=b),{"ABC":rows,"STALE":rows[:-1]},now)
        self.assertEqual(result["analyzed"],1)
        self.assertEqual(result["errors"],1)
        t=result["stocks"][0]["technical"]
        self.assertEqual(t["relative_volume"],1)
        self.assertIn("ema50",t)
        self.assertIn("support",t)

    def test_chart_matches_snapshot(self):
        from technical_snapshot import chart_history
        from full_market import extra
        now=datetime(2026,12,2,17)
        rows=[dict(published_date=(now.date()-timedelta(days=79-i)).isoformat(),close=100+i%7+i/2,open=100+i%7+i/2,high=102+i%7+i/2,low=98+i%7+i/2,traded_quantity=100+i) for i in range(80)]
        day=now.date().isoformat()
        bars=chart_history(rows,day)
        t=extra(rows,day)
        for key in ("close","rsi","macd","histogram","ema20","ema50","upper","lower"):
            self.assertAlmostEqual(bars[-1][key],t[key])
        self.assertEqual(bars[-1]["date"],day)
