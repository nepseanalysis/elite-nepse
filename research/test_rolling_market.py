import unittest
import json
from contextlib import chdir
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import rolling_market
from rolling_market import select_sessions,audit
class RollingTests(unittest.TestCase):
    def test_aggregation_failure_records_blocked_status(self):
        days = ["2026-11-30", "2026-12-01", "2026-12-07"]
        index = ("published_date,close,traded_amount\n"
                 + "".join(f"{day},100,1000\n" for day in days)).encode()
        with TemporaryDirectory() as directory, chdir(directory):
            research = Path("research")
            research.mkdir()
            (research / "verified-session-totals.json").write_text(
                json.dumps({day: {"sources": []} for day in days}))
            (research / "approved-benchmark-providers.json").write_text("{}")
            published = Path("broker-flow-report.json")
            published.write_text("previous report")
            with patch.object(rolling_market, "select_sessions", return_value=days), \
                 patch.object(rolling_market, "read", side_effect=[index, b"[]"]), \
                 patch.object(rolling_market, "market_benchmark", return_value=(1, 1000)), \
                 patch.object(rolling_market, "recover", side_effect=lambda *a, **k: (None, {})), \
                 patch.object(rolling_market, "aggregate", side_effect=ValueError("Invalid broker data")):
                with self.assertRaisesRegex(ValueError, "Invalid broker data"):
                    rolling_market.main()
            status = json.loads(Path("rolling-status.json").read_text())
            self.assertEqual(status["status"], "blocked")
            self.assertEqual(status["reason"], "Invalid broker data")
            self.assertEqual(status["signals"], [])
            self.assertEqual(published.read_text(), "previous report")

    def test_feed_failure_replaces_old_status_and_preserves_report(self):
        with TemporaryDirectory() as directory, chdir(directory):
            published = Path("broker-flow-report.json")
            published.write_text("previous report")
            status_path = Path("rolling-status.json")
            status_path.write_text('{"status": "reconciled"}')
            with patch.object(rolling_market, "read", side_effect=OSError("Feed unavailable")):
                with self.assertRaisesRegex(OSError, "Feed unavailable"):
                    rolling_market.main()
            status = json.loads(status_path.read_text())
            self.assertEqual(status["status"], "blocked")
            self.assertEqual(status["reason"], "Feed unavailable")
            self.assertEqual(status["signals"], [])
            self.assertEqual(published.read_text(), "previous report")

    def test_reports_every_blocked_session_without_publishing(self):
        days = ["2026-11-30", "2026-12-01", "2026-12-07"]
        benchmark = ("published_date,close,traded_amount\n"
                     + "".join(f"{day},100,1000\n" for day in days)).encode()
        manifest = json.dumps([{"date": day} for day in days]).encode()
        with TemporaryDirectory() as directory, chdir(directory):
            published = Path("broker-flow-report.json")
            published.write_text("previous report")
            with patch.object(rolling_market, "select_sessions", return_value=days), \
                 patch.object(rolling_market, "read", side_effect=[benchmark, manifest]), \
                 patch.object(rolling_market, "recover") as recover:
                with self.assertRaisesRegex(ValueError, "blocked on 3 of 3 sessions"):
                    rolling_market.main()
                recover.assert_not_called()
            status = json.loads(Path("rolling-status.json").read_text())
            self.assertEqual(status["session_failures"], {
                day: f"Independent contract count unavailable for {day}" for day in days
            })
            self.assertEqual(status["failed_session"], days[0])
            self.assertEqual(status["excluded_sessions"], ["2026-12-02", "2026-12-03", "2026-12-04"])
            self.assertEqual(status["completed_sessions"], [])
            self.assertEqual(status["signals"], [])
            self.assertEqual(published.read_text(), "previous report")

    def test_cutoff(self):
        rows=[dict(published_date="2026-11-"+str(d),close="100") for d in (24,25,26,27)]
        self.assertEqual(select_sessions(rows,datetime(2026,11,27,15)),["2026-11-24","2026-11-25","2026-11-26"])
        self.assertEqual(select_sessions(rows,datetime(2026,11,27,16)),["2026-11-25","2026-11-26","2026-11-27"])
        with self.assertRaises(ValueError): select_sessions(rows,datetime(2026,12,5,16))
    def test_weekends_and_unpublished_weekdays_are_skipped(self):
        rows = [dict(published_date=f"2026-12-{day:02}", close="100")
                for day in (2, 3, 4, 5, 6, 8)]
        self.assertEqual(select_sessions(rows, datetime(2026, 12, 7, 16)),
                         ["2026-12-02", "2026-12-03", "2026-12-04"])
        self.assertEqual(select_sessions(rows, datetime(2026, 12, 8, 16)),
                         ["2026-12-03", "2026-12-04", "2026-12-08"])
    def test_excluded_sessions_cannot_make_a_stale_window_current(self):
        rows = [dict(published_date=day, close="100") for day in
                ("2026-11-26", "2026-11-27", "2026-12-01", "2026-12-02",
                 "2026-12-03", "2026-12-04", "2026-12-07")]
        excluded = ("2026-12-02", "2026-12-03", "2026-12-04")
        with self.assertRaisesRegex(ValueError, "Missing or stale benchmark"):
            select_sessions(rows, datetime(2026, 12, 6, 16), excluded)
        self.assertEqual(select_sessions(rows, datetime(2026, 12, 7, 16), excluded),
                         ["2026-11-27", "2026-12-01", "2026-12-07"])
    def test_wrong_contract(self):
        raw=b"date,contract_no,quantity,amount\n2026-11-27,20261126001,1,100\n"
        with self.assertRaises(ValueError): audit(raw,"2026-11-27",len(raw),set())
    def test_size(self):
        with self.assertRaises(ValueError): audit(b"x","2026-11-27",2,set())
    def test_benchmark_count_gate(self):
        from rolling_market import benchmark_count
        day="2026-11-30"
        sources=[dict(origin=o,url="https://"+o+".example",date=day,scope="total_market",contract_count=2,turnover="1000",authorized=True) for o in ("a","b")]
        record=dict(independently_verified=True,sources=sources,scope="total_market",contract_count=2,turnover="1000.00")
        self.assertEqual(benchmark_count(day,"1000",{day:record}),2)
        for bad in ({}, {day:{**record,"independently_verified":False}}, {day:{**record,"contract_count":True}}, {day:{**record,"turnover":"1000.01"}}, {day:{**record,"sources":[]}}):
            with self.assertRaises(ValueError):
                benchmark_count(day,"1000",bad)
        from rolling_market import market_benchmark
        self.assertEqual(market_benchmark(day,{day:record}),(2,1000))
        for bad in ({**record,"scope":"index"}, {**record,"sources":[sources[0],sources[0]]}, {**record,"sources":[sources[0],{**sources[1],"authorized":False}]}, {**record,"sources":[sources[0],{**sources[1],"turnover":"999"}]}):
            with self.assertRaises(ValueError):
                market_benchmark(day,{day:bad})
