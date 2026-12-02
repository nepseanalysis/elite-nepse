import unittest, tempfile, json
from pathlib import Path
from unittest.mock import patch
import pattern_report as p
class PatternReportTests(unittest.TestCase):
    def test_calendar_nonoverlap_cost_and_sector(self):
        from datetime import date,timedelta
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); (root/'charts').mkdir()
            bars=[dict(date=str(date(2026,1,1)+timedelta(days=i)),open=100,close=100,high=102,low=98) for i in range(100)]
            stocks=[dict(symbol=s,sector=k,chart_available=True) for s,k in [('A','Bank'),('B','Hydro')]]
            (root/'technical-snapshot.json').write_text(json.dumps(dict(as_of=bars[-1]['date'],stocks=stocks)))
            for s in stocks:
                (root/'charts'/(s['symbol']+'.json')).write_text(json.dumps(dict(symbol=s['symbol'],as_of=bars[-1]['date'],bars=bars)))
            with patch.object(p,'ROOT',root): d=p.build()
            self.assertEqual(d['cutoff'],bars[70]['date'])
            self.assertEqual(d['stocks'],2)
            self.assertEqual(d['signals'],[])
            for k in ['baseline','doji']:
                self.assertEqual(d['groups'][k]['train']['n'],22)
                self.assertEqual(d['groups'][k]['holdout']['n'],10)
                self.assertAlmostEqual(d['groups'][k]['holdout']['mean_net_long'],100*(.995/1.005-1))
                self.assertEqual(d['groups'][k]['holdout']['net_sd'],0)
                self.assertIsNone(d['groups'][k]['holdout']['mean_over_sd'])
                self.assertEqual(d['groups'][k]['eligible_stocks'],0)
                self.assertEqual(d['sectors']['Bank'][k]['holdout']['n'],5)
            self.assertEqual(d['groups']['bullish']['holdout']['n'],0)
            self.assertEqual(d['inference']['qualified'],[])
            self.assertEqual(d['inference']['status'],'withheld')
            for c in (0,.0025,.005,.01):
                self.assertAlmostEqual(d['groups']['baseline']['holdout']['cost_sensitivity'][str(c)],100*((1-c)/(1+c)-1))
            self.assertEqual(len(d['walk_forward']),4)
            for w in d['walk_forward']:
                self.assertIsNone(w['selected'])
                self.assertIsNone(w['selected_test'])
            self.assertEqual(set(d['inference']['block_sensitivity']),{'5','15','20'})
            for report in [d['inference'],*d['inference']['block_sensitivity'].values()]:
                self.assertEqual(report['family_size'],9)
                self.assertEqual(report['qualified'],[])
                for row in report['results']:
                    self.assertIsNone(row['holm_p'])
                    self.assertIsNone(row['ci95'])
                    self.assertTrue(row['block_coverage_only'])

    def test_holm_known_values(self):
        rows=[dict(p=.01),dict(p=.04),dict(p=.03),dict(p=None,holm_p=None)]
        p.holm(rows,4)
        for row,expected in zip(rows,[.04,.09,.09,None]):
            if expected is None:self.assertIsNone(row['holm_p'])
            else:self.assertAlmostEqual(row['holm_p'],expected)
    def test_bootstrap_indices(self):
        class Fixed:
            def randrange(self,n):return n-1
        self.assertEqual(p.bootstrap_indices(7,3,Fixed()),[4,5,6,4,5,6,4])
    def test_effective_sessions(self):
        self.assertIsNone(p.effective_sessions([[1,1]]*40,[[1,1]]*40))
        a=[[float(i//10),1] for i in range(80)]
        n=p.effective_sessions(a,[[0,1]]*80)
        self.assertGreater(n,0)
        self.assertLess(n,80)
