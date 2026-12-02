import unittest
import sync_benchmark as s
import datetime as dt

class SyncTests(unittest.TestCase):
    def test_merge(self):
        oldrow=dict(date="2026-12-01",open=10,high=12,low=9,ltp=11)
        newrow=dict(oldrow,date="2026-12-02")
        old=dict(rows=[oldrow],verified=False,matched_rows=1)
        a={oldrow["date"]:oldrow,newrow["date"]:newrow}
        self.assertEqual(s.merge(old,a,{}),old)
        result=s.merge(old,a,a)
        self.assertEqual(result["matched_rows"],2)
        self.assertEqual(s.merge(result,a,a),result)
        with self.assertRaises(ValueError):
            s.merge(old,a,{newrow["date"]:dict(newrow,ltp=10)})
    def test_cutoff_and_invalid(self):
        header="published_date,open,high,low,close\n"
        self.assertEqual(s.parse(header+"2026-12-02,10,12,9,11\n",dt.date(2026,12,1)),{})
        with self.assertRaises(ValueError):
            s.parse(header+"2026-12-01,10,8,9,11\n",dt.date(2026,12,1))

if __name__=="__main__":
    unittest.main()
