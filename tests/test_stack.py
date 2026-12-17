"""Regression tests on synthetic data. They need only the Python standard library.

Run from the repository root:  python3 -m unittest discover tests
"""
import ast
import pathlib
import sqlite3
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "GSC-setup"))
import import_log  # noqa: E402

SITE = "sc-domain:example.com"
BIGQUERY_ONLY = {"url_appearance_breakdown.sql"}   # needs the export's search-appearance columns


def schema():
    """The SCHEMA string from basic_gsc_pull.py, read without importing the Google client."""
    tree = ast.parse((ROOT / "GSC-setup" / "basic_gsc_pull.py").read_text())
    for node in tree.body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "SCHEMA":
            return node.value.value
    raise AssertionError("SCHEMA not found")


def new_db():
    db = sqlite3.connect(":memory:")
    db.executescript(schema())
    import_log.ensure(db)
    return db


def site_row(db, day, query, clicks, impressions, position=5.0, anonymised=0):
    db.execute("INSERT INTO searchdata_site_impression VALUES (?,?,?,?,?,?,?,?,?,?)",
               (day, SITE, query, anonymised, "gbr", "WEB", "DESKTOP",
                impressions, clicks, (position - 1) * impressions))


def url_row(db, day, url, query, clicks, impressions, position=5.0, anonymised=0):
    db.execute("INSERT INTO searchdata_url_impression VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
               (day, SITE, url, query, anonymised, 0, "gbr", "WEB", "DESKTOP",
                impressions, clicks, (position - 1) * impressions))


def run(db, report):
    return db.execute((ROOT / "queries" / report).read_text()).fetchall()


class EveryReportRuns(unittest.TestCase):
    def test_every_local_report_runs(self):
        db = new_db()
        site_row(db, "2026-09-10", "squat", 5, 100)
        url_row(db, "2026-09-10", "https://example.com/blog/a", "squat", 5, 100)
        reports = sorted(p for p in (ROOT / "queries").rglob("*.sql") if p.name not in BIGQUERY_ONLY)
        self.assertGreaterEqual(len(reports), 35)
        for path in reports:
            with self.subTest(report=path.name):
                db.execute(path.read_text()).fetchall()


class NewLost(unittest.TestCase):
    def setUp(self):
        self.db = new_db()
        # A: absent before, clicks now.  B: 0 clicks before, clicks now.
        # C: clicks before, 0 clicks now.  D: clicks in both.  E: absent now, clicks before.
        for q, prev, now in (("b", 0, 10), ("c", 10, 0), ("d", 5, 5)):
            site_row(self.db, "2026-08-10", q, prev, 100)
            site_row(self.db, "2026-09-10", q, now, 100)
        site_row(self.db, "2026-09-10", "a", 10, 100)
        site_row(self.db, "2026-08-10", "e", 7, 100)

    def test_zero_click_transitions_count(self):
        got = {(r[1], r[0]) for r in run(self.db, "site/comparisons/site_new_lost_queries.sql")}
        self.assertEqual(got, {("a", "new"), ("b", "new"), ("c", "lost"), ("e", "lost")})

    def test_pages(self):
        db = new_db()
        url_row(db, "2026-08-10", "https://example.com/b", "x", 0, 100)
        url_row(db, "2026-09-10", "https://example.com/b", "x", 10, 100)
        url_row(db, "2026-08-10", "https://example.com/c", "x", 10, 100)
        url_row(db, "2026-09-10", "https://example.com/c", "x", 0, 100)
        got = {(r[1], r[0]) for r in run(db, "url/comparisons/url_new_lost_pages.sql")}
        self.assertEqual(got, {("https://example.com/b", "new"), ("https://example.com/c", "lost")})


class Weekly(unittest.TestCase):
    def test_a_week_across_the_year_end_is_one_week_that_starts_on_monday(self):
        db = new_db()
        for day in ("2025-12-29", "2025-12-31", "2026-01-01", "2026-01-04", "2026-01-05"):
            site_row(db, day, "squat", 1, 10)
        rows = run(db, "site/trends/site_trend_weekly.sql")
        self.assertEqual([(r[0], r[1]) for r in rows], [("2025-12-29", 4), ("2026-01-05", 1)])

    def test_url_weekly(self):
        db = new_db()
        for day in ("2025-12-31", "2026-01-01"):
            url_row(db, day, "https://example.com/blog/a", "squat", 1, 10)
        rows = run(db, "url/trends/url_trend_weekly.sql")
        self.assertEqual([(r[0], r[1]) for r in rows], [("2025-12-29", 2)])


class StrikingDistance(unittest.TestCase):
    POSITIONS = {"p10": 10.0, "p10_5": 10.5, "p20": 20.0, "p20_5": 20.5}

    def test_site_more_than_10_up_to_20(self):
        db = new_db()
        for q, pos in self.POSITIONS.items():
            site_row(db, "2026-09-10", q, 1, 200, position=pos)
        got = {r[0] for r in run(db, "site/site_striking_distance.sql")}
        self.assertEqual(got, {"p10_5", "p20"})

    def test_url_more_than_10_up_to_20(self):
        db = new_db()
        for q, pos in self.POSITIONS.items():
            url_row(db, "2026-09-10", "https://example.com/blog/a", q, 1, 200, position=pos)
        got = {r[1] for r in run(db, "url/url_striking_distance.sql")}
        self.assertEqual(got, {"p10_5", "p20"})


class Footprint(unittest.TestCase):
    def test_anonymised_rows_stay_in_totals_but_not_in_the_query_count(self):
        db = new_db()
        url_row(db, "2026-09-10", "https://example.com/a", "squat", 3, 30)
        url_row(db, "2026-09-10", "https://example.com/b", "", 2, 20, anonymised=1)
        (month, queries, pages, clicks, impressions), = run(db, "url/trends/url_footprint_trend.sql")
        self.assertEqual((month, queries, pages, clicks, impressions), ("2026-09", 1, 2, 5, 50))


class ImportLog(unittest.TestCase):
    T = "searchdata_site_impression"
    BQ = import_log.bigquery_source("proj", "searchconsole")

    def api_import(self, db, day, rows):
        for i in range(rows):
            site_row(db, day, f"q{i}", 1, 10)
        import_log.record_api(db, self.T, day, SITE, "WEB", rows)

    def test_bigquery_replaces_an_old_api_day(self):
        db = new_db()
        self.api_import(db, "2025-01-01", 3)
        self.assertTrue(import_log.bigquery_needs_import(db, self.T, "2025-01-01", SITE, self.BQ, 0, recent=False))
        import_log.record_bigquery(db, self.T, "2025-01-01", SITE, self.BQ, 0, 4)
        self.assertFalse(import_log.bigquery_needs_import(db, self.T, "2025-01-01", SITE, self.BQ, 0, recent=False))

    def test_a_revised_export_is_imported_again(self):
        db = new_db()
        import_log.record_bigquery(db, self.T, "2025-01-01", SITE, self.BQ, 0, 4)
        self.assertTrue(import_log.bigquery_needs_import(db, self.T, "2025-01-01", SITE, self.BQ, 1, recent=False))

    def test_imports_are_tracked_per_dataset(self):
        db = new_db()
        import_log.record_bigquery(db, self.T, "2025-01-01", SITE, self.BQ, 0, 4)
        other = import_log.bigquery_source("proj", "other_property")
        self.assertTrue(import_log.bigquery_needs_import(db, self.T, "2025-01-01", SITE, other, 0, recent=False))

    def test_api_never_writes_over_bigquery_even_in_the_refresh_window(self):
        db = new_db()
        import_log.record_bigquery(db, self.T, "2026-09-10", SITE, self.BQ, 0, 4)
        reason = import_log.api_skip_reason(db, self.T, "2026-09-10", SITE, "WEB", refresh_from="2026-09-01")
        self.assertEqual(reason, "BigQuery imported this day")

    def test_api_refreshes_its_own_recent_days(self):
        db = new_db()
        self.api_import(db, "2026-09-10", 2)
        self.assertIsNone(import_log.api_skip_reason(db, self.T, "2026-09-10", SITE, "WEB", "2026-09-01"))

    def test_an_empty_api_day_is_not_fetched_again(self):
        db = new_db()
        self.api_import(db, "2025-01-01", 0)
        self.assertEqual(import_log.api_skip_reason(db, self.T, "2025-01-01", SITE, "WEB", "2026-09-01"),
                         "imported before")

    def test_a_database_from_before_the_log_is_not_fetched_again(self):
        db = new_db()
        site_row(db, "2025-01-01", "squat", 1, 10)
        # API rows (no anonymised rows): the rule from before the log, per search type.
        self.assertEqual(import_log.api_skip_reason(db, self.T, "2025-01-01", SITE, "WEB", "2026-09-01"),
                         "imported before the import log")
        self.assertIsNone(import_log.api_skip_reason(db, self.T, "2025-01-01", SITE, "IMAGE", "2026-09-01"))
        # Inside the refresh window too: the rows may be BigQuery's from a quiet day.
        self.assertEqual(import_log.api_skip_reason(db, self.T, "2025-01-01", SITE, "WEB", "2024-01-01"),
                         "imported before the import log")
        self.assertIsNone(import_log.api_skip_reason(db, self.T, "2025-01-02", SITE, "WEB", "2026-09-01"))
        # Anonymised rows: BigQuery wrote the day, so the API never writes over it.
        site_row(db, "2025-01-01", "", 1, 10, anonymised=1)
        for search_type, refresh_from in (("WEB", "2024-01-01"), ("IMAGE", "2026-09-01")):
            self.assertEqual(import_log.api_skip_reason(db, self.T, "2025-01-01", SITE, search_type, refresh_from),
                             "BigQuery rows from before the import log")

    def test_bigquery_replaces_the_api_log_entries(self):
        db = new_db()
        self.api_import(db, "2025-01-01", 3)
        import_log.record_bigquery(db, self.T, "2025-01-01", SITE, self.BQ, 0, 4)
        rows = db.execute("SELECT source, search_type FROM import_log").fetchall()
        self.assertEqual(rows, [(self.BQ, "ALL")])


class BigQueryCompatible(unittest.TestCase):
    def test_no_report_uses_a_bare_union(self):
        """BigQuery rejects UNION without ALL or DISTINCT; SQLite has no UNION DISTINCT, so reports use UNION ALL."""
        import re
        for path in (ROOT / "queries").rglob("*.sql"):
            with self.subTest(report=path.name):
                self.assertIsNone(re.search(r"\bUNION\b(?!\s+(ALL|DISTINCT)\b)", path.read_text(), re.I))


class YearOverYear(unittest.TestCase):
    def test_previous_period_is_364_days_back_on_the_same_weekdays(self):
        import datetime as dt, re
        for path in (ROOT / "queries").rglob("*yoy*.sql"):
            with self.subTest(report=path.name):
                (a, b), (c, d) = [tuple(dt.date.fromisoformat(x) for x in m)
                                  for m in re.findall(r"BETWEEN '([0-9-]+)' AND '([0-9-]+)'", path.read_text())]
                self.assertEqual((a - c).days, 364)
                self.assertEqual((b - d).days, 364)
                self.assertEqual(a.weekday(), c.weekday())


class Movers(unittest.TestCase):
    def test_each_page_appears_once_whatever_period_it_is_in(self):
        db = new_db()
        url_row(db, "2026-08-10", "https://example.com/both", "x", 5, 50)
        url_row(db, "2026-09-10", "https://example.com/both", "x", 9, 50)
        url_row(db, "2026-09-10", "https://example.com/now", "x", 4, 50)
        url_row(db, "2026-08-10", "https://example.com/before", "x", 7, 50)
        rows = run(db, "url/url_page_movers.sql")
        self.assertEqual(sorted((r[0], r[3]) for r in rows),
                         [("https://example.com/before", -7), ("https://example.com/both", 4), ("https://example.com/now", 4)])


if __name__ == "__main__":
    unittest.main()
