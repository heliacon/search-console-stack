"""Toolkit reports on synthetic data with hand-computed answers, and the BigQuery SQL they generate.

Scenario (site sc-domain:example.com, host example.com). Current 2026-11-01..14 vs previous 2026-10-18..31, per day:
  URL table: /a (depth1) 10 clicks / 100 impressions now, 20 / 100 before; /a/b (depth2) 5/50 now, 5/100 before;
             home 3/30 in both.
  Site table: "acme shoes" 4/20 in both; "red shoes" 11/150 now, 21/200 before; anonymised 3/10 in both.
  So both tables have 18 clicks/day now and 28 before (cross-check gap 0).
"""
import datetime as dt
import json
import pathlib
import sqlite3
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
from test_stack import schema  # noqa: E402
from toolkit import run as R  # noqa: E402
from toolkit.reports import REPORTS, periods  # noqa: E402

SITE = "sc-domain:example.com"
CFG = json.loads((ROOT / "toolkit" / "config.example.json").read_text())
CFG.update({"site_url": SITE, "host": "example.com", "project": "proj", "dataset": "searchconsole"})
CFG["query_classes"]["brand_regex"] = "acme"


def days(start, n):
    s = dt.date.fromisoformat(start)
    return [(s + dt.timedelta(days=i)).isoformat() for i in range(n)]


def make_db(path, spike_day=None):
    db = sqlite3.connect(path); db.executescript(schema())
    url = lambda day, u, c, i: db.execute("INSERT INTO searchdata_url_impression VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                                          (day, SITE, u, "q", 0, 0, "gbr", "WEB", "DESKTOP", i, c, 4.0 * i))
    site = lambda day, q, a, c, i: db.execute("INSERT INTO searchdata_site_impression VALUES (?,?,?,?,?,?,?,?,?,?)",
                                              (day, SITE, q, a, "gbr", "WEB", "DESKTOP", i, c, 4.0 * i))
    for period, d1, d2, rs in (("now", (10, 100), (5, 50), (11, 150)), ("prev", (20, 100), (5, 100), (21, 200))):
        for day in days("2026-11-01" if period == "now" else "2026-10-18", 14):
            url(day, "https://example.com/a", *d1); url(day, "https://example.com/a/b", *d2); url(day, "https://example.com/", 3, 30)
            site(day, "acme shoes", 0, 4, 20); site(day, "red shoes", 0, *rs); site(day, "", 1, 3, 10)
            if day == spike_day:
                site(day, "spike", 0, 200, 400); url(day, "https://example.com/spike", 200, 400)
    db.commit(); db.close()


def run_report(name, cfg, start="2026-11-01", end="2026-11-14", compare="previous", excl=(), **opts):
    res = R.run_report(name, cfg, "sqlite", start, end, compare, "WEB", list(excl), opts)
    return res["rows"], res["notes"]


class Toolkit(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.cfg = dict(CFG, sqlite_db=str(pathlib.Path(self.tmp.name) / "t.db"))
        make_db(self.cfg["sqlite_db"])

    def tearDown(self):
        self.tmp.cleanup()

    def test_periods(self):
        self.assertEqual(periods("2026-11-01", "2026-11-14", "previous", CFG)[1], (dt.date(2026, 10, 18), dt.date(2026, 10, 31)))
        b = periods("2026-11-01", "2026-11-14", "yoy", CFG)[1]
        self.assertEqual(b, (dt.date(2025, 11, 2), dt.date(2025, 11, 15)))
        self.assertEqual(b[0].weekday(), dt.date(2026, 11, 1).weekday())

    def test_overview_per_day_and_cross_check(self):
        rows, notes = run_report("overview", self.cfg)
        site = [r for r in rows if r["source_table"] == "searchdata_site_impression"][0]
        self.assertEqual((site["clicks_per_day_now"], site["clicks_per_day_prev"], site["clicks_change_per_day"]), (18, 28, -10))
        self.assertEqual(site["position_now"], 5.0)
        self.assertTrue(notes[0].endswith("- ok"), notes)

    def test_contribution_by_segment(self):
        rows = {r["segment"]: r for r in run_report("contribution", self.cfg)[0]}
        a = rows["depth1"]
        self.assertEqual((a["clicks_change_per_day"], a["share_of_total_change_pct"], a["from_impressions"], a["from_click_rate"]),
                         (-10, 100.0, 0, -10))
        b = rows["depth2"]   # impressions halved, CTR doubled: the two effects cancel
        self.assertEqual((b["clicks_change_per_day"], b["from_impressions"], b["from_click_rate"]), (0, -2.5, 2.5))
        self.assertEqual(rows["home"]["clicks_change_per_day"], 0)

    def test_excluded_day_keeps_per_day_values(self):
        rows = {r["segment"]: r for r in run_report("contribution", self.cfg, excl=["2026-11-02"])[0]}
        self.assertEqual(rows["depth1"]["clicks_per_day_now"], 10)

    def test_query_classes(self):
        rows = {r["query_class"]: r for r in run_report("query_classes", self.cfg)[0]}
        self.assertEqual({k: v["clicks_change_per_day"] for k, v in rows.items()}, {"brand": 0, "non-brand": -10, "anonymised": 0})

    def test_no_brand_pattern_means_no_brand_class(self):
        cfg = json.loads(json.dumps(self.cfg)); cfg["query_classes"]["brand_regex"] = ""
        self.assertEqual({r["query_class"] for r in run_report("query_classes", cfg)[0]}, {"non-brand", "anonymised"})

    def test_reach(self):
        rows = {r["segment"]: r for r in run_report("reach", self.cfg)[0]}
        self.assertEqual((rows["depth1"]["pages_now"], rows["depth1"]["pages_prev"]), (1, 1))

    def test_weekly_weeks_and_events(self):
        rows = run_report("weekly", self.cfg)[0]
        self.assertEqual([r["week_start"] for r in rows], ["2026-10-26", "2026-11-02", "2026-11-09"])
        self.assertIn("google core", rows[2]["events"])
        self.assertEqual(rows[1]["events"], "")

    def test_missing_days_use_the_days_with_data(self):
        """The export lags: a current period ending after the data stops must not be divided by calendar days."""
        rows, notes = run_report("overview", self.cfg, start="2026-11-01", end="2026-11-17")   # 14 days of data of 17
        site = [r for r in rows if r["source_table"] == "searchdata_site_impression"][0]
        self.assertEqual(site["clicks_per_day_now"], 18)
        self.assertTrue(any("has data on 14 of 17 days" in n for n in notes), notes)

    def test_each_report_divides_by_days_in_its_own_table(self):
        """An interrupted pull left 3 site-table days missing; URL-table reports must still divide by 14."""
        db = sqlite3.connect(self.cfg["sqlite_db"])
        db.execute("DELETE FROM searchdata_site_impression WHERE data_date IN ('2026-11-03','2026-11-04','2026-11-05')"); db.commit(); db.close()
        rows, notes = run_report("contribution", self.cfg)
        self.assertEqual({r["segment"]: r["clicks_per_day_now"] for r in rows}["depth1"], 10)
        self.assertEqual(notes, [])
        rows, notes = run_report("query_classes", self.cfg)
        self.assertEqual({r["query_class"]: r["clicks_per_day_now"] for r in rows}["brand"], 4)
        self.assertTrue(any("searchdata_site_impression" in n and "11 of 14" in n for n in notes), notes)

    def test_discover_runs_on_the_url_table_without_site_rows(self):
        db = sqlite3.connect(self.cfg["sqlite_db"])
        for day in days("2026-10-18", 28):
            db.execute("INSERT INTO searchdata_url_impression VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                       (day, SITE, "https://example.com/a", "", 0, 0, "gbr", "DISCOVER", "MOBILE", 50, 5, 0.0))
        db.commit(); db.close()
        sql, dsql, a, b = R.build("contribution", self.cfg, "sqlite", "2026-11-01", "2026-11-14", "previous", "DISCOVER", [])
        nd = {}
        for r in R.run_sqlite(dsql, self.cfg)[0]: nd.setdefault(r["source_table"], {})[r["period"]] = r["days"]
        rows, _ = REPORTS["contribution"].derive(R.run_sqlite(sql, self.cfg)[0], self.cfg, a, b, [], nd)
        self.assertEqual(rows[0]["clicks_per_day_now"], 5)

    def test_brand_pattern_with_its_own_flag_is_not_doubled(self):
        from toolkit.reports import insensitive
        self.assertEqual([insensitive(p) for p in ("acme", "(?i)acme", "(?s)acme", "(?si)acme")],
                         ["(?i)acme", "(?i)acme", "(?si)acme", "(?si)acme"])
        cfg = json.loads(json.dumps(self.cfg)); cfg["query_classes"]["brand_regex"] = "(?i)acme"
        sql = R.build("query_classes", cfg, "sqlite", "2026-11-01", "2026-11-14", "previous", "WEB", [])[0]
        self.assertNotIn("(?i)(?i)", sql)
        self.assertIn("brand", {r["query_class"] for r in run_report("query_classes", cfg)[0]})

    def test_overview_survives_an_empty_table(self):
        db = sqlite3.connect(self.cfg["sqlite_db"]); db.execute("DELETE FROM searchdata_url_impression"); db.commit(); db.close()
        rows, notes = run_report("overview", self.cfg)
        self.assertEqual([r["source_table"] for r in rows], ["searchdata_site_impression"])
        self.assertTrue(notes[0].endswith("CHECK"))

    def test_click_change_parts_add_up_after_rounding(self):
        from toolkit.reports import change_rows
        import random
        rnd = random.Random(5)
        for _ in range(2000):
            raw = [{"k": "x", "period": "now", "clicks": rnd.randint(0, 999), "impressions": rnd.randint(1, 9999), "position_sum": 0},
                   {"k": "x", "period": "prev", "clicks": rnd.randint(0, 999), "impressions": rnd.randint(1, 9999), "position_sum": 0}]
            r = change_rows(raw, "k", {"now": rnd.randint(1, 31), "prev": rnd.randint(1, 31)})[0]
            self.assertAlmostEqual(r["from_impressions"] + r["from_click_rate"], r["clicks_change_per_day"], places=6)

    def test_brand_pattern_is_case_insensitive(self):
        cfg = json.loads(json.dumps(self.cfg)); cfg["query_classes"]["brand_regex"] = "ACME"
        self.assertIn("brand", {r["query_class"] for r in run_report("query_classes", cfg)[0]})

    def test_ambiguous_input_is_refused(self):
        for kw in ({"search_type": "ALL"}, {"exclude": [" 2026-11-02"]}, {"exclude": ["20261102"]}, {"compare": "yoy", "end": "2027-11-01"}):
            args = dict(report="overview", cfg=self.cfg, engine="sqlite", start="2026-11-01", end="2026-11-14",
                        compare="previous", search_type="WEB", exclude=[]); args.update(kw)
            with self.subTest(kw=kw), self.assertRaises(SystemExit):
                R.build(**args)

    def test_placeholder_host_is_refused(self):
        p = pathlib.Path(self.tmp.name) / "c.json"; p.write_text(json.dumps(dict(self.cfg, host="<www.example.com>")))
        with self.assertRaises(SystemExit):
            R.load_config(str(p))

    def test_outlier_day_found_even_when_other_days_are_identical(self):
        make_db(self.cfg["sqlite_db"] + "2", spike_day="2026-11-05")
        rows = run_report("outlier_days", dict(self.cfg, sqlite_db=self.cfg["sqlite_db"] + "2"))[0]
        self.assertEqual([r["day"] for r in rows if r["outlier"]], ["2026-11-05"])


class BigQuerySQL(unittest.TestCase):
    def test_every_report_builds_bigquery_sql_without_sqlite_constructs(self):
        for name in REPORTS:
            with self.subTest(report=name):
                sql = "\n".join(w[1] for w in R.windows(name, CFG, "bigquery", "2026-11-01", "2026-11-14", "yoy", "WEB",
                                                          ["2026-11-02"], {"day": "2026-11-05", "segment": "depth1"}))
                self.assertIn("`proj.searchconsole.searchdata_", sql)
                self.assertRegex(sql, r"DATE '2026-\d\d-\d\d'")
                for bad in ("strftime", " REGEXP ", "weekday 1", "= 1 THEN"):
                    self.assertNotIn(bad, sql)

    def test_apostrophes_are_escaped_for_bigquery(self):
        cfg = json.loads(json.dumps(CFG)); cfg["query_classes"]["brand_regex"] = "macy's"
        sql = R.build("query_classes", cfg, "bigquery", "2026-11-01", "2026-11-14", "previous", "WEB", [])[0]
        self.assertIn("'(?i)macy\\'s'", sql)
        self.assertNotIn("''", sql)

    def test_placeholder_config_is_refused(self):
        with self.assertRaises(SystemExit):
            R.load_config(str(ROOT / "toolkit" / "config.example.json"))


if __name__ == "__main__":
    unittest.main()


class NewKeySplit(unittest.TestCase):
    def test_a_new_key_is_all_impressions_like_a_lost_one(self):
        # BUG-1217: a page with no impressions before was put down entirely to click rate
        from toolkit.reports import change_rows
        raw = [{"k": "new", "period": "now", "clicks": 70, "impressions": 700, "position_sum": 0.0},
               {"k": "lost", "period": "prev", "clicks": 70, "impressions": 700, "position_sum": 0.0}]
        rows = {r["k"]: r for r in change_rows(raw, "k", {"now": 7, "prev": 7})}
        self.assertEqual((rows["new"]["from_impressions"], rows["new"]["from_click_rate"]), (10.0, 0.0))
        self.assertEqual((rows["lost"]["from_impressions"], rows["lost"]["from_click_rate"]), (-10.0, 0.0))
