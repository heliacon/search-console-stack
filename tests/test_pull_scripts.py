"""End-to-end tests of both pull scripts' main(), with fake Google clients (no network, no packages).

They prove the scripts use the import log: BigQuery replaces API days, the API never writes over
BigQuery, and a revised export is imported again.
"""
import importlib.util
import pathlib
import sqlite3
import sys
import tempfile
import types
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
SETUP = ROOT / "GSC-setup"
SITE = "sc-domain:example.com"
SITE_COLUMNS = ("data_date", "site_url", "query", "is_anonymized_query", "country", "search_type",
                "device", "impressions", "clicks", "sum_top_position")
URL_COLUMNS = ("data_date", "site_url", "url", "query", "is_anonymized_query", "is_anonymized_discover",
               "country", "search_type", "device", "impressions", "clicks", "sum_position")


class FakeSearchAnalytics:
    """The API: one WEB row per day, 10 clicks; no rows for other search types."""
    def query(self, siteUrl, body):
        rows = []
        if body["type"] == "web":
            keys = {"query": "api-query", "page": "https://example.com/a", "country": "gbr", "device": "DESKTOP"}
            rows = [{"keys": [keys[d] for d in body["dimensions"]], "clicks": 10, "impressions": 100,
                     "position": 3.0}]
        return types.SimpleNamespace(execute=lambda: {"rows": rows})


class FakeApiClient:
    def searchanalytics(self):
        return FakeSearchAnalytics()


def fake_google_modules(epochs, data_queries):
    """Fake google.cloud.bigquery and google.oauth2.service_account modules.
    epochs: {day: epoch_version} that ExportLog reports. data_queries: a list that logs each data query."""
    class Param:
        def __init__(self, name, _type, value):
            self.name, self.value = name, value

    class JobConfig:
        def __init__(self, query_parameters):
            self.params = {p.name: p.value for p in query_parameters}

    class Client:
        def __init__(self, project=None, credentials=None):
            pass

        def query(self, sql, job_config):
            p = job_config.params
            if "ExportLog" in sql:
                rows = [{"data_date": d, "namespace": ns, "epoch_version": e}
                        for d, e in epochs.items() if p["start"] <= d <= p["end"]
                        for ns in ("searchdata_url_impression", "searchdata_site_impression")]
            else:
                day = p["day"]
                data_queries.append(day)
                if "searchdata_site_impression" in sql:
                    values = (day, SITE, "bq-query", 0, "gbr", "WEB", "DESKTOP", 200, 20, 400.0)
                    rows = [dict(zip(SITE_COLUMNS, values))]
                else:
                    values = (day, SITE, "https://example.com/a", "bq-query", 0, 0, "gbr", "WEB", "DESKTOP",
                              200, 20, 400.0)
                    rows = [dict(zip(URL_COLUMNS, values))]
            return types.SimpleNamespace(result=lambda **_: rows)

    bigquery = types.ModuleType("google.cloud.bigquery")
    bigquery.Client, bigquery.QueryJobConfig, bigquery.ScalarQueryParameter = Client, JobConfig, Param
    service_account = types.ModuleType("google.oauth2.service_account")
    service_account.Credentials = types.SimpleNamespace(from_service_account_file=lambda _f: None)
    discovery = types.ModuleType("googleapiclient.discovery")
    discovery.build = lambda *a, **k: FakeApiClient()
    modules = {"google": types.ModuleType("google"), "google.cloud": types.ModuleType("google.cloud"),
               "google.cloud.bigquery": bigquery, "google.oauth2": types.ModuleType("google.oauth2"),
               "google.oauth2.service_account": service_account,
               "googleapiclient": types.ModuleType("googleapiclient"), "googleapiclient.discovery": discovery,
               "google.auth": types.ModuleType("google.auth"),
               "google.auth.transport": types.ModuleType("google.auth.transport"),
               "google.auth.transport.requests": types.ModuleType("google.auth.transport.requests"),
               "google_auth_oauthlib": types.ModuleType("google_auth_oauthlib"),
               "google_auth_oauthlib.flow": types.ModuleType("google_auth_oauthlib.flow")}
    modules["google.cloud"].bigquery = bigquery
    modules["google.oauth2"].service_account = service_account
    modules["google.oauth2.credentials"] = types.ModuleType("google.oauth2.credentials")
    modules["google.oauth2.credentials"].Credentials = object
    modules["google.auth.transport.requests"].Request = object
    modules["google_auth_oauthlib.flow"].InstalledAppFlow = object
    return modules


def load(script, modules):
    """Import a pull script fresh, with the fake modules, and without leaving them in sys.modules."""
    with mock.patch.dict(sys.modules, modules), mock.patch.object(sys, "path", [str(SETUP)] + sys.path):
        spec = importlib.util.spec_from_file_location(script, SETUP / f"{script}.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    return module


class PullScripts(unittest.TestCase):
    DAYS = ("2025-01-01", "2025-01-02")

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_file = str(pathlib.Path(self.tmp.name) / "gsc.db")
        self.data_queries = []
        self.epochs = {d: 0 for d in self.DAYS}

    def tearDown(self):
        self.tmp.cleanup()

    def run_api(self):
        api = load("basic_gsc_pull", fake_google_modules(self.epochs, self.data_queries))
        api.SITE_URL, api.START_DATE, api.END_DATE, api.DB_FILE = SITE, self.DAYS[0], self.DAYS[-1], self.db_file
        api.connect_google = lambda: FakeApiClient()
        with mock.patch("builtins.print"):
            api.main()

    def run_bigquery(self):
        bq = load("basic_big_query_pull", fake_google_modules(self.epochs, self.data_queries))
        bq.START_DATE, bq.END_DATE, bq.DB_FILE = self.DAYS[0], self.DAYS[-1], self.db_file
        bq.REFRESH_DAYS = 0   # no "recent" days, so the skip rules decide every day
        with mock.patch("builtins.print"):
            bq.main()

    def site_clicks(self):
        with sqlite3.connect(self.db_file) as db:
            return dict(db.execute("SELECT data_date, SUM(clicks) FROM searchdata_site_impression "
                                   "GROUP BY data_date").fetchall())

    def test_bigquery_replaces_api_days_and_the_api_does_not_write_back(self):
        self.run_api()
        self.assertEqual(self.site_clicks(), {d: 10 for d in self.DAYS})      # API figures
        self.run_bigquery()
        self.assertEqual(self.site_clicks(), {d: 20 for d in self.DAYS})      # BigQuery replaced them
        self.run_api()                                                         # all days are in its refresh window
        self.assertEqual(self.site_clicks(), {d: 20 for d in self.DAYS})      # BigQuery kept

    def test_bigquery_skips_imported_days_and_imports_revised_days_again(self):
        self.run_bigquery()
        self.assertEqual(len(self.data_queries), 4)                            # 2 days x 2 tables
        self.run_bigquery()
        self.assertEqual(len(self.data_queries), 4)                            # nothing new
        self.epochs["2025-01-01"] = 1                                          # Google revised one day
        self.run_bigquery()
        self.assertEqual(self.data_queries[4:], ["2025-01-01", "2025-01-01"])

    def test_the_database_is_readable_by_its_owner_only(self):
        self.run_api()
        self.assertEqual(pathlib.Path(self.db_file).stat().st_mode & 0o777, 0o600)


if __name__ == "__main__":
    unittest.main()
