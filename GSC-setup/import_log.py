"""The import log: a record of what each pull script wrote, for each table, day and property.

Both pull scripts write to the same tables. The log decides which script may write a day:

- BigQuery always wins. The export is exact and keeps the anonymised queries. The API figures
  are approximate. So the API script never writes over a day that BigQuery imported, and the
  BigQuery script imports each day at least once, even if the API wrote it first.
- Google can revise an exported day. ExportLog then shows a higher epoch_version (0 the first
  time Google saves the day, plus 1 for each revision). The BigQuery script imports the day again.
- A successful import is logged even when it has no rows. So an empty day is not fetched again
  on each run.
- A day with rows but no log entry is from a database made before the log. The BigQuery script
  imports it once. The API script never writes anonymised-query rows, so if the day has them,
  BigQuery wrote it and the API script does not write over it. Otherwise the API script fetches
  only the search types with no rows. It does not refresh those days, because a BigQuery day can
  also have no anonymised rows (a quiet day).

The log does not change the report tables or the reports. basic_check.py shows a summary of it.
"""
import datetime as dt

SCHEMA = """
CREATE TABLE IF NOT EXISTS import_log (
    table_name TEXT, data_date TEXT, site_url TEXT,
    search_type TEXT,          -- the API imports one search type at a time; BigQuery imports ALL
    source TEXT,               -- 'api' or 'bigquery:<project>.<dataset>'
    epoch_version INTEGER,     -- from ExportLog; NULL for the API
    row_count INTEGER, imported_at TEXT,
    PRIMARY KEY (table_name, data_date, site_url, search_type, source)
);
"""
ALL_TYPES = "ALL"
# Google: the API returns at most 50,000 rows per day per search type per property. At the cap,
# the API keeps the top rows only, so the day is incomplete.
API_ROW_CAP = 50_000


def ensure(db):
    db.executescript(SCHEMA)


def _now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def bigquery_source(project, dataset):
    """One export dataset holds one property, so the dataset identifies the property."""
    return f"bigquery:{project}.{dataset}"


def bigquery_needs_import(db, table, day, site_url, source, epoch_version, recent):
    """True if the BigQuery script must import this day for this property."""
    if recent:
        return True
    logged = db.execute(
        "SELECT MAX(epoch_version) FROM import_log "
        "WHERE table_name=? AND data_date=? AND site_url=? AND source=?",
        (table, day, site_url, source),
    ).fetchone()[0]
    return logged is None or (epoch_version or 0) > logged


def record_bigquery(db, table, day, site_url, source, epoch_version, count):
    """Log a BigQuery import of one day for one property, also when it has no rows."""
    # The API entries for this day and property are replaced, like their rows. The entries of
    # other export datasets are kept, so two datasets for one property do not undo each other.
    db.execute(
        "DELETE FROM import_log WHERE table_name=? AND data_date=? AND site_url=? AND source='api'",
        (table, day, site_url),
    )
    db.execute(
        "INSERT OR REPLACE INTO import_log VALUES (?,?,?,?,?,?,?,?)",
        (table, day, site_url, ALL_TYPES, source, epoch_version, count, _now()),
    )


def api_skip_reason(db, table, day, site_url, search_type, refresh_from):
    """None if the API script must download this day. Otherwise the reason to skip it."""
    has_bigquery = db.execute(
        "SELECT 1 FROM import_log WHERE table_name=? AND data_date=? AND site_url=? "
        "AND source LIKE 'bigquery:%'",
        (table, day, site_url),
    ).fetchone()
    if has_bigquery:
        return "BigQuery imported this day"
    logged = db.execute(
        "SELECT 1 FROM import_log WHERE table_name=? AND data_date=? AND site_url=?",
        (table, day, site_url),
    ).fetchone()
    if not logged and db.execute(
        f"SELECT 1 FROM {table} WHERE data_date=? AND site_url=? AND is_anonymized_query=1 LIMIT 1",
        (day, site_url),
    ).fetchone():
        return "BigQuery rows from before the import log"
    if not logged and db.execute(
        f"SELECT 1 FROM {table} WHERE data_date=? AND site_url=? AND search_type=? LIMIT 1",
        (day, site_url, search_type),
    ).fetchone():
        return "imported before the import log"
    if day >= refresh_from:
        return None
    if db.execute(
        "SELECT 1 FROM import_log WHERE table_name=? AND data_date=? AND site_url=? "
        "AND search_type=?",
        (table, day, site_url, search_type),
    ).fetchone():
        return "imported before"
    return None


def record_api(db, table, day, site_url, search_type, count):
    db.execute(
        "INSERT OR REPLACE INTO import_log VALUES (?,?,?,?,?,?,?,?)",
        (table, day, site_url, search_type, "api", None, count, _now()),
    )
