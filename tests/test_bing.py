"""The Bing stub on responses in Microsoft's documented JSON format (no network, no key)."""
import pathlib
import sqlite3
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "GSC-setup"))
import basic_bing_pull as B  # noqa: E402

SITE = "https://www.example.com/"
FAKE = {
    "GetRankAndTrafficStats": [{"Date": "/Date(1765008000000-0800)/", "Clicks": 12, "Impressions": 340},
                               {"Date": "/Date(1765094400000-0800)/", "Clicks": 9, "Impressions": 310}],
    "GetQueryStats": [{"Date": "/Date(1764979200000-0800)/", "Query": "acme shoes", "Clicks": 30, "Impressions": 900,
                       "AvgImpressionPosition": 3.2, "AvgClickPosition": 2.1}],
    "GetPageStats": [{"Date": "/Date(1764979200000-0800)/", "Query": "https://www.example.com/a", "Clicks": 20, "Impressions": 500,
                      "AvgImpressionPosition": 4.0, "AvgClickPosition": 3.0}],
}


class BingStub(unittest.TestCase):
    def test_dates_use_the_stated_offset(self):
        # 1765008000000 ms = 2025-12-06T08:00Z; at -0800 that is midnight on 6 Dec 2025
        self.assertEqual(B.bing_date("/Date(1765008000000-0800)/"), "2025-12-06")
        self.assertEqual(B.bing_date("/Date(1765008000000)/"), "2025-12-06")
        with self.assertRaises(ValueError):
            B.bing_date("2025-12-06")

    def test_pull_writes_three_separate_tables_and_replaces_on_rerun(self):
        db = sqlite3.connect(":memory:")
        fetch = lambda method, params: FAKE[method]
        self.assertEqual(B.pull(db, "k", SITE, fetch), {"bing_site_daily": 2, "bing_query_weekly": 1, "bing_page_weekly": 1})
        B.pull(db, "k", SITE, fetch)                                   # a re-run replaces, never doubles
        self.assertEqual(db.execute("SELECT COUNT(*), SUM(clicks) FROM bing_site_daily").fetchone(), (2, 21))
        self.assertEqual(db.execute("SELECT week_date, query, clicks, avg_click_position FROM bing_query_weekly").fetchone(),
                         ("2025-12-05", "acme shoes", 30, 2.1))
        self.assertEqual(db.execute("SELECT page FROM bing_page_weekly").fetchone(), ("https://www.example.com/a",))
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertNotIn("searchdata_site_impression", tables)        # never written into Google's tables

    def test_bing_reports_run_on_the_pulled_tables(self):
        db = sqlite3.connect(":memory:"); B.pull(db, "k", SITE, lambda m, p: FAKE[m])
        root = pathlib.Path(__file__).resolve().parent.parent / "queries" / "bing"
        sql = (root / "bing_weekly_queries.sql").read_text().replace("2026-09-01", "2025-11-01").replace("2026-11-30", "2025-12-31")
        self.assertEqual(db.execute(sql).fetchall()[0][:4], ("acme shoes", 30, 900, 0.0333))
        sql = (root / "bing_site_daily.sql").read_text().replace("2026-09-01", "2025-11-01").replace("2026-11-30", "2025-12-31")
        self.assertEqual([r[0] for r in db.execute(sql)], ["2025-12-06", "2025-12-07"])

    def test_no_key_is_refused(self):
        import os
        old = os.environ.pop("BING_WEBMASTER_API_KEY", None)
        try:
            with self.assertRaises(SystemExit):
                B.main()
        finally:
            if old: os.environ["BING_WEBMASTER_API_KEY"] = old


if __name__ == "__main__":
    unittest.main()
