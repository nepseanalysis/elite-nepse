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
