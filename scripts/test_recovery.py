import unittest, tempfile, pathlib, json, datetime, io, http.client, urllib.error, os, hashlib
from unittest.mock import patch
import update_market as m
import v12_fetch_broker_summary as b

class RecoveryTests(unittest.TestCase):
    def test_retry_success(self):
        with patch.object(m.urllib.request,'urlopen',side_effect=[http.client.RemoteDisconnected(),TimeoutError(),io.BytesIO(b'{"ok":true}')]) as f, patch.object(m.time,'sleep') as sleep:
            self.assertEqual(m.fetch_page(None),{'ok':True})
            self.assertEqual(f.call_count,3)
            self.assertEqual([x.args[0] for x in sleep.call_args_list],[2,4])
    def test_retry_exhaustion(self):
        with patch.object(m.urllib.request,'urlopen',side_effect=TimeoutError) as f, patch.object(m.time,'sleep'):
            with self.assertRaises(TimeoutError):m.fetch_page(None)
            self.assertEqual(f.call_count,3)
    def test_permanent_http_error(self):
        with patch.object(m.urllib.request,'urlopen',side_effect=urllib.error.HTTPError('https://example.com',403,'Forbidden',{},None)) as f, patch.object(m.time,'sleep') as sleep:
            with self.assertRaises(urllib.error.HTTPError):m.fetch_page(None)
            self.assertEqual(f.call_count,1)
            sleep.assert_not_called()
    def test_stale_and_duplicate_preserve_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            old=os.getcwd()
            try:
                os.chdir(tmp)
                p=pathlib.Path('data/market.json');p.parent.mkdir()
                p.write_text('{"instruments":{}}')
                original=p.read_bytes()
                today=datetime.datetime.now(m.ZoneInfo('Asia/Kathmandu')).date()
                for day,count in [(today-datetime.timedelta(days=5),1),(today-datetime.timedelta(days=1),2)]:
                    row=dict(symbol='TEST',businessDate=str(day),closePrice=100)
                    with patch.object(m,'fetch_page',return_value=dict(number=0,content=[row]*count,last=True,totalElements=count)):
                        with self.assertRaisesRegex(ValueError,'Stale snapshot|Invalid or duplicate row'):m.main()
                    self.assertEqual(p.read_bytes(),original)
            finally:os.chdir(old)
    def test_same_size_archive_revision(self):
        with tempfile.TemporaryDirectory() as tmp:
            old=os.getcwd()
            try:
                os.chdir(tmp)
                days=['2026-11-25','2026-11-26','2026-11-27']
                raw={b.ROOT+'data/floorsheet/floorsheet_'+d+'.csv':('date,contract_no,stock_symbol,buyer,seller,quantity,rate\n'+d+','+str(i)+',TEST,58,42,10,100.25\n').encode() for i,d in enumerate(days)}
                index=[dict(date=d,csv_url=u,size_bytes=len(raw[u])) for d,u in zip(days,raw)]
                def download(url,limit):return json.dumps(index).encode() if url==b.INDEX else raw[url]
                with patch.object(b,'download',side_effect=download),patch.dict(os.environ,{'V12_SESSIONS':'3'}):
                    b.main()
                    u=index[0]['csv_url'];before=hashlib.sha256(raw[u]).hexdigest()
                    raw[u]=raw[u].replace(b',10,100.25',b',20,100.25')
                    b.main()
                    audit=json.loads(pathlib.Path('research/generated/broker_audit.json').read_text())
                    self.assertEqual(audit['archive_revisions'][days[0]],dict(previous=before,current=hashlib.sha256(raw[u]).hexdigest()))
            finally:os.chdir(old)

    def test_cached_fallback_preserves_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            old=os.getcwd()
            try:
                os.chdir(tmp)
                p=pathlib.Path("data/market.json");p.parent.mkdir()
                p.write_text('{"instruments":{"TEST":[{"date":"2026-11-30","close":100}]},"updated_at":"original"}')
                original=p.read_bytes()
                with patch.object(m.urllib.request,"urlopen",side_effect=http.client.RemoteDisconnected) as fetch, patch.object(m.time,"sleep"):
                    self.assertFalse(m.run())
                    self.assertEqual(fetch.call_count,3)
                self.assertEqual(p.read_bytes(),original)
            finally:os.chdir(old)

    def test_fallback_without_cache_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            old=os.getcwd()
            try:
                os.chdir(tmp)
                with patch.object(m,"main",side_effect=TimeoutError):
                    with self.assertRaises(TimeoutError):m.run()
                self.assertFalse(pathlib.Path("data/market.json").exists())
            finally:os.chdir(old)

    def test_validation_error_not_swallowed(self):
        with patch.object(m,"main",side_effect=ValueError("Incomplete snapshot")):
            with self.assertRaisesRegex(ValueError,"Incomplete snapshot"):m.run()
