"""Playbooks end to end on a synthetic two-year history with known answers.

History (site sc-domain:example.com, host example.com), every day 2024-11-01..2026-11-30, search type WEB:
  /a (depth1): 10 clicks / 100 impressions a day; from 2026-11-10 (inside the Nov 2026 core update) 4 / 100.
  /a/b (depth2): 5 / 50 a day throughout.
  Site table: "acme shoes" 4/20 (brand); "red shoes" = depth1 clicks + 1 (non-brand); anonymised 0/10.
  Spike: 2026-10-20 has +300 clicks on /spike and "spike" (an outlier in October).
So in Nov 2026 vs Oct 2026 the fall is all depth1 and all non-brand, all from click rate (impressions unchanged).
"""
import datetime as dt
import json
import pathlib
import sqlite3
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "tests"))
from toolkit.demo import make_history, schema  # noqa: E402,F401  (one history for the tests and the tutorial)
from test_toolkit import CFG  # noqa: E402

SITE = "sc-domain:example.com"


class Playbooks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); t = pathlib.Path(cls.tmp.name)
        make_history(str(t / "h.db"))
        cfg = dict(CFG, sqlite_db=str(t / "h.db")); (t / "config.json").write_text(json.dumps(cfg))
        cls.cfg_path, cls.out = str(t / "config.json"), str(t / "runs")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def ask(self, playbook, start, end, *extra):
        r = subprocess.run([sys.executable, "-m", "toolkit.run", "ask", playbook, "--start", start, "--end", end,
                            "--config", self.cfg_path, "--out", self.out, "--json", *extra], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        return json.loads(r.stdout.strip().splitlines()[-1])

    def text(self, res):
        return "\n".join(t for t, _s in res["findings"])

    def test_traffic_change_finds_the_cause_and_the_spike(self):
        res = self.ask("traffic_change", "2026-11-03", "2026-11-30")      # previous period 2026-10-06..2026-11-02
        t = self.text(res)
        self.assertIn("non-brand", t); self.assertIn("depth1", t)
        self.assertIn("Clicks per day 25.71 -> 10.5 (-59.2%)", t)       # with the spike: (15*28 + 300)/28 = 25.71
        self.assertIn("2026-10-20", t)                                   # the October spike is found
        self.assertIn("without those outlier days the change is -30.0%", t)   # 15/day -> 10.5/day
        self.assertIn("core 2026-11-10", t)                              # the update overlapping the window
        self.assertIn("The same two periods last year changed by 0.0%", t)
        self.assertTrue(any("search type WEB" in x for x in res["limits"]))
        self.assertTrue((pathlib.Path(res["saved"]) / "FINDINGS.md").exists())
        runs = json.loads((pathlib.Path(res["saved"]) / "findings.json").read_text())["runs"]
        self.assertEqual(len(runs), len(set(runs)), "every run must have its own folder")

    def test_update_impact_puts_the_fall_inside_the_window(self):
        t = self.text(self.ask("update_impact", "2026-10-01", "2026-11-30"))
        self.assertRegex(t, r"core update 2026-11-10\.\.2026-11-24[^\n]*?\]: clicks per day -6\.00")
        self.assertIn("overlaps core 2026-11-24: the two cannot be separated", t)   # dashboard: Nov ends the day Dec starts
        self.assertIn("https://example.com/a -6", t)

    def test_yoy_health_says_seasonality_cannot_be_settled_with_two_years(self):
        t = self.text(self.ask("yoy_health", "2026-10-06", "2026-11-30"))
        self.assertIn("2026-11", t)
        self.assertIn("seasonality cannot be settled", t)

    def test_visibility_runs_both_comparisons(self):
        t = self.text(self.ask("visibility", "2026-11-03", "2026-11-30"))
        self.assertIn("previous period", t); self.assertIn("same weekdays last year", t)

    def test_diagnose_drills_a_real_drop_to_the_page_and_the_day(self):
        res = self.ask("diagnose", "2026-11-10", "2026-11-30")         # previous period 2026-10-20..2026-11-09 holds the spike
        t = self.text(res)
        self.assertIn("29.3 -> 9.0 clicks/day", t)                      # (15*21 + 300)/21 = 29.29; 4 + 5 = 9
        self.assertIn("Level 0 - did clicks change?", t); self.assertIn("beyond normal day-to-day variation", t)
        self.assertIn("mostly click rate", t)                           # impressions barely move: 179 -> 150
        self.assertIn("Level 2b", t); self.assertNotIn("Level 2a", t)
        self.assertRegex(t, r"depth1 -20\.29/day \(100\.0% of the change, adj\. p=0\.0")
        self.assertIn("inside depth1", t); self.assertIn("https://example.com/a -6", t)
        self.assertIn("The strongest step is on 2026-11-10 (15.0 -> 9.0 clicks/day", t)   # BUG-1210: not the spike
        self.assertIn("Level 2b - by device", t); self.assertIn("DESKTOP impressions 178.6 -> 150.0/day, CTR 0.1640 -> 0.0600", t)
        self.assertTrue(any("search appearance (rich results) not tested" in x for x in res["limits"]))
        both = [p.name for p in pathlib.Path(res["saved"]).iterdir() if p.is_dir() and "_daily_both" in p.name]
        self.assertEqual(len(both), 1, both)                               # BUG-1211: not run a second time
        self.assertIn("The same two periods last year changed by 0.0%", t)
        self.assertTrue(any("timing, not cause" in x for x in res["limits"]))

    def test_diagnose_stops_at_level_0_when_nothing_changed(self):
        t = self.text(self.ask("diagnose", "2025-03-03", "2025-03-30"))
        self.assertIn("Stopped at level 0", t); self.assertNotIn("Level 1", t)

    def test_diagnose_refuses_to_test_under_7_days(self):
        t = self.text(self.ask("diagnose", "2026-11-25", "2026-11-28"))
        self.assertIn("fewer than 7 days with data in a period: no test possible", t)

    def test_unknown_playbook_is_refused(self):
        r = subprocess.run([sys.executable, "-m", "toolkit.run", "ask", "nope", "--start", "2026-11-01", "--end", "2026-11-02",
                            "--config", self.cfg_path, "--out", self.out], cwd=ROOT, capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)


class RunnerActions(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); t = pathlib.Path(self.tmp.name)
        make_history(str(t / "h.db")); self.db = str(t / "h.db")
        self.cfg = dict(CFG, sqlite_db=self.db); self.cfg_path = str(t / "config.json")
        pathlib.Path(self.cfg_path).write_text(json.dumps(self.cfg)); self.out = str(t / "runs")

    def tearDown(self):
        self.tmp.cleanup()

    def cli(self, *args, ok=True):
        r = subprocess.run([sys.executable, "-m", "toolkit.run", *args, "--config", self.cfg_path, "--out", self.out],
                           cwd=ROOT, capture_output=True, text=True)
        if ok: self.assertEqual(r.returncode, 0, r.stderr[-1500:])
        return r

    def test_every_standard_report_translates_for_bigquery(self):
        from toolkit import run as R
        bq = dict(self.cfg, engine="bigquery", project="proj", dataset="searchconsole")
        for path in sorted(p for p in (ROOT / "queries").rglob("*.sql") if p.parent.name != "bing"):   # Bing: local only
            with self.subTest(report=path.name):
                sql = R.translate(path.read_text(), bq, "bigquery")
                for bad in ("strftime", "'weekday 1'", "-- "):
                    self.assertNotIn(bad, sql)
                self.assertIn("`proj.searchconsole.searchdata_", sql)
                if path.name != "url_appearance_breakdown.sql":   # BigQuery-only columns
                    R.run_sqlite(R.translate(path.read_text(), self.cfg, "sqlite"), self.cfg)   # still valid on SQLite

    def test_sqlfile_replaces_dates_with_set(self):
        r = self.cli("sqlfile", "queries/site/site_overview.sql", "--set", "2026-09-01=2026-11-01", "--set", "2026-09-30=2026-11-30", "--json")
        rows = json.loads(r.stdout.strip().splitlines()[-1])["rows"]
        self.assertEqual(rows[0]["clicks"], 15 * 9 + 9 * 21)                 # 1-9 Nov: 15/day, 10-30 Nov: 9/day

    def test_check_passes_then_catches_a_change(self):
        self.cli("record", "--start", "2026-11-01", "--end", "2026-11-07", "--label", "first week")
        self.assertIn("ok", self.cli("check").stdout)
        db = sqlite3.connect(self.db); db.execute("DELETE FROM searchdata_site_impression WHERE data_date='2026-11-03'"); db.commit(); db.close()
        r = self.cli("check", ok=False)
        self.assertNotEqual(r.returncode, 0); self.assertIn("CHANGED", r.stdout)

    def test_refresh_runs_the_standard_set_and_lists_changes(self):
        self.cli("refresh", "--days", "14")
        db = sqlite3.connect(self.db)
        db.execute("INSERT INTO searchdata_site_impression VALUES ('2026-12-01',?,'red shoes',0,'gbr','WEB','DESKTOP',120,5,360.0)", (SITE,))
        db.execute("INSERT INTO searchdata_url_impression VALUES ('2026-12-01',?,'https://example.com/a','q',0,0,'gbr','WEB','DESKTOP',100,4,300.0)", (SITE,))
        db.commit(); db.close()
        r = self.cli("refresh", "--days", "14")
        self.assertIn("Changes since refresh-2026-11-30-WEB-14d", r.stdout)
        root = pathlib.Path(self.out) / "refresh-2026-12-01-WEB-14d"
        self.assertEqual(len([d for d in root.iterdir() if d.is_dir()]), 6)
        summary = (root / "SUMMARY.md").read_text()                       # BUG-1222: one line per report, with and without alerts
        for name in ("overview", "contribution", "query_classes", "reach", "outlier_days", "weekly"):
            self.assertRegex(summary, rf"(?m)^- {name}: \d+ rows")


class ReviewFixes(unittest.TestCase):
    """One test per finding of the independent review of the playbooks and runner."""
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); t = pathlib.Path(cls.tmp.name)
        make_history(str(t / "h.db")); cls.cfg = dict(CFG, sqlite_db=str(t / "h.db"))
        cls.cfg_path = str(t / "config.json"); pathlib.Path(cls.cfg_path).write_text(json.dumps(cls.cfg)); cls.out = str(t / "runs")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def ask(self, *args):
        r = subprocess.run([sys.executable, "-m", "toolkit.run", "ask", *args, "--config", self.cfg_path, "--out", self.out, "--json"],
                           cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr[-1500:])
        return "\n".join(t for t, _s in json.loads(r.stdout.strip().splitlines()[-1])["findings"])

    def test_an_update_window_without_data_is_not_measured_not_zero(self):
        t = self.ask("update_impact", "--start", "2026-10-01", "--end", "2026-12-20")   # data ends 30 Nov; core 16 Dec ongoing
        self.assertIn("core update 2026-12-16..ongoing", t)
        self.assertRegex(t, r"core update 2026-12-16\.\.ongoing[^\n]*not measured")
        self.assertNotRegex(t, r"core update 2026-12-16\.\.ongoing[^\n]*\+0\.00")

    def test_update_window_is_not_clipped_and_flags_overlapping_before_days(self):
        from toolkit.reports import plan_update_windows
        plan = {l: (a, b) for l, a, b in plan_update_windows(self.cfg, "2026-11-20", "2026-11-30", "previous", {})}
        a, b = next(v for l, v in plan.items() if l.startswith("core update 2026-11-10..2026-11-24"))
        self.assertEqual((str(a[0]), str(b[1])), ("2026-11-10", "2026-11-09"))   # whole rollout; before = days before it
        lab = [l for l, *_ in plan_update_windows(self.cfg, "2026-12-01", "2026-12-10", "previous", {}) if l.startswith("spam")][0]
        self.assertIn("overlap core 2026-11-24", lab)

    def test_qualified_table_names_are_not_qualified_twice(self):
        from toolkit import run as R
        bq = dict(self.cfg, project="p", dataset="d")
        sql = R.translate((ROOT / "queries/url/url_appearance_breakdown.sql").read_text(), bq, "bigquery")
        self.assertIn("`p.d.searchdata_url_impression`", sql)
        self.assertEqual(sql.count("searchdata_url_impression"), sql.count("`p.d.searchdata_url_impression`"))

    def test_named_excluded_day_does_not_make_a_year_incomplete(self):
        self.cfg_x = dict(self.cfg, exclude_days=["2026-10-20"])
        p = pathlib.Path(self.tmp.name) / "cx.json"; p.write_text(json.dumps(self.cfg_x))
        r = subprocess.run([sys.executable, "-m", "toolkit.run", "ask", "yoy_health", "--start", "2026-10-06", "--end", "2026-11-30",
                            "--config", str(p), "--out", self.out, "--json"], cwd=ROOT, capture_output=True, text=True)
        res = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertFalse(any("this year" in x and "missing days" in x for x in res["limits"]), res["limits"])

    def test_bq_text_columns_and_nan_stay_text(self):
        from toolkit.run import coerce
        rows = coerce([{"key": "007", "query": "nan", "clicks": "12", "position_sum": "3.5", "x": "inf"}])
        self.assertEqual(rows[0], {"key": "007", "query": "nan", "clicks": 12, "position_sum": 3.5, "x": "inf"})

    def test_record_refuses_a_loose_date(self):
        r = subprocess.run([sys.executable, "-m", "toolkit.run", "record", "--start", "2026-1-1", "--end", "2026-01-07",
                            "--config", self.cfg_path, "--out", self.out], cwd=ROOT, capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)


if __name__ == "__main__":
    unittest.main()
