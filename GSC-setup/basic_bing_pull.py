"""Bing Webmaster Tools data into the local SQLite database.

EXPERIMENTAL stub. It is written to Microsoft's documentation and tested on responses in the documented format. It
has not yet run against the live API.

Bing reports differently from Google, so its data goes into its own tables and is never mixed with the Search Console
tables:
  - bing_site_daily: one row per day with clicks and impressions, from GetRankAndTrafficStats, "updated every day"
  - bing_query_weekly: one row per week and query with clicks, impressions, average impression position and average
    click position, from GetQueryStats, "updated every week"
  - bing_page_weekly: the same per page, from GetPageStats
The API has no date range and no paging. Each call returns what Bing has. The Bing UI keeps up to about 24 months.
The API does not return CTR. Compute it as clicks / impressions. Bing's two position fields are its own measures. Do
not compare them with Google's average position.

Access needs an API key from Bing Webmaster Tools, under Settings > API access. Set BING_WEBMASTER_API_KEY in the
environment and never commit it. Set SITE_URL below as the site is verified in Bing. Run from GSC-setup/:
    BING_WEBMASTER_API_KEY=... python basic_bing_pull.py
Docs: https://learn.microsoft.com/en-us/bingwebmaster/ uses the JSON protocol. SOAP and POX retired on 31 August 2026.
"""
import datetime as dt
import json
import os
import re
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request

# --- Change these settings ---
SITE_URL = "https://www.example.com/"
DB_FILE = "gsc.db"

BASE = "https://ssl.bing.com/webmaster/api.svc/json/"
SCHEMA = """
CREATE TABLE IF NOT EXISTS bing_site_daily (
    data_date TEXT, site_url TEXT, clicks INTEGER, impressions INTEGER,
    PRIMARY KEY (data_date, site_url));
CREATE TABLE IF NOT EXISTS bing_query_weekly (
    week_date TEXT, site_url TEXT, query TEXT, clicks INTEGER, impressions INTEGER,
    avg_impression_position REAL, avg_click_position REAL,
    PRIMARY KEY (week_date, site_url, query));
CREATE TABLE IF NOT EXISTS bing_page_weekly (
    week_date TEXT, site_url TEXT, page TEXT, clicks INTEGER, impressions INTEGER,
    avg_impression_position REAL, avg_click_position REAL,
    PRIMARY KEY (week_date, site_url, page));
"""


def bing_date(value):
    """'/Date(1734307200000-0800)/' to '2024-12-15', the date in the stated offset."""
    match = re.match(r"/Date\((-?\d+)([+-]\d{4})?\)/", value or "")
    if not match:
        raise ValueError(f"unexpected Bing date {value!r}")
    milliseconds = int(match.group(1))
    offset = match.group(2) or "+0000"
    offset_minutes = (1 if offset[0] == "+" else -1) * (int(offset[1:3]) * 60 + int(offset[3:]))
    return (dt.datetime(1970, 1, 1) + dt.timedelta(milliseconds=milliseconds, minutes=offset_minutes)).date().isoformat()


def call(method, key, fetch=None, **params):
    """One JSON call. It returns the list inside {"d": [...]} and backs off on 429 and 5xx."""
    if fetch:
        return fetch(method, params)
    url = BASE + method + "?" + urllib.parse.urlencode(dict(params, apikey=key))
    for attempt in range(5):
        try:
            with urllib.request.urlopen(url, timeout=60) as response:
                return json.load(response).get("d") or []
        except urllib.error.HTTPError as error:
            if error.code in (429, 500, 502, 503) and attempt < 4:
                # Retry-After is in seconds or is an HTTP date. A date gets the default wait.
                retry_after = error.headers.get("Retry-After") or ""
                time.sleep(int(retry_after) if retry_after.isdigit() else 5 * (attempt + 1))
                continue
            body = error.read().decode("utf-8", "replace")[:300]
            raise SystemExit(f"Bing {method}: HTTP {error.code} {body}")
    return []


def pull(db, key, site, fetch=None):
    """Write all three tables for one site. Rows replace earlier rows for the same day or week, because Bing revises
    them."""
    db.executescript(SCHEMA)
    daily = call("GetRankAndTrafficStats", key, fetch, siteUrl=site)
    with db:
        for row in daily:
            db.execute("INSERT OR REPLACE INTO bing_site_daily VALUES (?,?,?,?)",
                       (bing_date(row["Date"]), site, int(row.get("Clicks") or 0), int(row.get("Impressions") or 0)))
    counts = {"bing_site_daily": len(daily)}
    for method, table in (("GetQueryStats", "bing_query_weekly"), ("GetPageStats", "bing_page_weekly")):
        rows = call(method, key, fetch, siteUrl=site)
        with db:
            for row in rows:
                db.execute(f"INSERT OR REPLACE INTO {table} VALUES (?,?,?,?,?,?,?)",
                           (bing_date(row["Date"]), site, row.get("Query") or "", int(row.get("Clicks") or 0),
                            int(row.get("Impressions") or 0), row.get("AvgImpressionPosition"), row.get("AvgClickPosition")))
        counts[table] = len(rows)
    return counts


def main():
    key = os.environ.get("BING_WEBMASTER_API_KEY")
    if not key:
        raise SystemExit("set BING_WEBMASTER_API_KEY (Bing Webmaster Tools > Settings > API access); never commit it")
    with sqlite3.connect(DB_FILE) as db:
        os.chmod(DB_FILE, 0o600)
        counts = pull(db, key, SITE_URL)
    for table, row_count in counts.items():
        print(f"{table}: {row_count} rows")
    print("Done:", DB_FILE)


if __name__ == "__main__":
    main()
