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

    def test_third_provider(self):
        from decimal import Decimal
        raw = "date,open,high,low,close,change,percentChange,turnover\n2026-12-02,2629.85,2640.23,2626.59,2631.65,3.14,0.11,5214648996.38\n"
        a = s.parse(raw, dt.date(2026,12,2), date_field="date", turnover_field="turnover")
        day = "2026-12-02"
        self.assertEqual(a[day]["turnover"], Decimal("5214648996.38"))
        old = dict(rows=[dict(date="2026-12-01",open=10,high=12,low=9,ltp=11)],verified=False,matched_rows=1)
        self.assertEqual(s.merge(old,a,{},a)["rows"][-1]["ltp"],2631.65)
        with self.assertRaises(ValueError):
            s.merge(old,a,{}, {day:dict(a[day],turnover=Decimal("1"))})
        self.assertEqual(s.merge(old,a,{},{}),old)

    def test_transport_outage_quorum(self):
        import io
        from urllib.error import URLError
        old = dict(rows=[dict(date="2026-12-01",open=10,high=12,low=9,ltp=11)],verified=False,matched_rows=1)
        def opener(url, timeout):
            i = s.URLS.index(url)
            if i == 1:
                raise URLError("offline")
            header = "published_date,open,high,low,close,traded_amount" if i == 0 else "date,open,high,low,close,turnover"
            return io.BytesIO((header+"\n2026-12-02,10,12,9,11,100\n").encode())
        feeds = s.load_feeds(old, dt.date(2026,12,2), opener)
        self.assertEqual(len(feeds),2)
        self.assertEqual(s.merge(old,*feeds)["matched_rows"],2)
        def one(url, timeout):
            if url != s.URLS[0]:
                raise TimeoutError("offline")
            return opener(url, timeout)
        with self.assertRaisesRegex(ValueError,"Insufficient"):
            s.load_feeds(old,dt.date(2026,12,2),one)
        def invalid(url, timeout):
            if url == s.URLS[2]:
                return io.BytesIO(b"date,open,high,low,close,turnover\n2026-12-02,10,8,9,11,100\n")
            return opener(url,timeout)
        with self.assertRaisesRegex(ValueError,"Invalid OHLC"):
            s.load_feeds(old,dt.date(2026,12,2),invalid)

if __name__=="__main__":
    unittest.main()
