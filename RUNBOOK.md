# Runbook: run the analyses yourself

Everything here runs in a terminal from the repository root, with no agent. It works on the local SQLite copy
(`GSC-setup/gsc.db`, the default) and directly on the BigQuery export. Copy a block, change the dates, paste.

## Once per site: the config

```
cp toolkit/config.example.json toolkit/config.json
```

Open `toolkit/config.json` and set:

| Field | Set it to |
|---|---|
| `site_url` | the property as it appears in the data, for example `sc-domain:example.com` |
| `host` | for example `www.example.com` |
| `sqlite_db` | `GSC-setup/gsc.db` (the local copy) |
| `query_classes.brand_regex` | your brand name and variants, for example `acme\|acmee\|acme shop` (case is ignored) |
| `segments.patterns` | URL patterns for your page types (the defaults group pages by URL depth) |
| `engine` | `sqlite` (local) or `bigquery`, with `project` and `dataset` |

Check it works (the last 4 weeks against the 4 before; change the dates):

```
python3 -m toolkit.run run overview \
  --start 2026-11-03 --end 2026-11-30
```

The note `cross-check ... - ok` means the two tables agree.

## Answer a question

Each block prints numbered findings with their sources and limits. It saves them under `runs/`.

**Why did clicks drop (or rise)?**
```
python3 -m toolkit.run ask traffic_change \
  --start 2026-11-03 --end 2026-11-30
```
Against the same weeks last year instead: add `--compare yoy`.

**Did a Google update hit us?** (a range that starts a few weeks before the update)
```
python3 -m toolkit.run ask update_impact \
  --start 2026-10-01 --end 2026-11-30
```

**How are we doing against last year? Is it seasonal?**
```
python3 -m toolkit.run ask yoy_health \
  --start 2026-09-01 --end 2026-11-30
```

**Are we showing for fewer pages or searches?**
```
python3 -m toolkit.run ask visibility \
  --start 2026-11-03 --end 2026-11-30
```

**Why did click rate fall: ranking or presentation?**
```
python3 -m toolkit.run run ctr_drivers \
  --start 2026-11-03 --end 2026-11-30
```

**What happened on one day?**
```
python3 -m toolkit.run run outlier_days \
  --start 2026-11-01 --end 2026-11-30
python3 -m toolkit.run run outlier_drivers \
  --start 2026-11-01 --end 2026-11-30 --day 2026-11-14
```

**Is the brand pattern missing variants?**
```
python3 -m toolkit.run run brand_helper \
  --start 2026-11-01 --end 2026-11-30
```

All reports: `python3 -m toolkit.run list`. All playbooks: `python3 -m toolkit.run playbooks`.

## Watch the latest numbers: the dashboard

```
python3 -m toolkit.run dashboard --serve
```

Open http://127.0.0.1:8765/ in a browser. The page shows the latest 28 days against the 28 before: stat tiles, the
main chart, what drove the change, the pages and queries that gained and lost most, and the top pages and queries.
It reads the local database again each time you open or refresh it (at most every 30 seconds), so it follows each new pull. On BigQuery it
rebuilds at most once an hour, because each rebuild runs queries you pay for. The refresh button at the bottom right
rebuilds it now, at most once every 5 minutes on BigQuery. If a rebuild fails, the page says why and shows the last
build that worked. The page answers only at 127.0.0.1 or localhost, and only its own button can refresh it, so
another website cannot read it or run up queries. Ctrl+C stops it. If it runs in the background, end the process
(for example `kill` with its process ID).

Without `--serve`, `dashboard` writes `dashboard.html` once and prints its path. Add `--start` and `--end` for a
chosen period, or give a run folder: `python3 -m toolkit.run dashboard runs/<folder>`.

## Make a page with charts

```
python3 -m toolkit.run render runs/<the folder printed above>
```

Open `report.html` from that folder in a browser.

## Take the results to a chat app

```
python3 -m toolkit.run pack runs/<the folder printed above> --redact-queries
```

Upload `PACK-redacted.md` from that folder. It holds the results and the reporting rules, not the database. Leave out
`--redact-queries` to keep the query text.

## Keep it honest over time

Record a closed period once (one that ended at least a week ago), then check it before reporting new numbers:
```
python3 -m toolkit.run record \
  --start 2026-10-01 --end 2026-10-31 --label "October"
python3 -m toolkit.run check
```

Add a site change to the timeline (deploys, migrations, template changes):
```
python3 -m toolkit.run event add \
  --date 2026-11-05 --what "new product template"
```

Bring Google update dates in line with the Search Status Dashboard (look first, then write):
```
python3 -m toolkit.run events sync
python3 -m toolkit.run events sync --write
```

## A weekly routine with an alert

Runs the standard reports on the latest 28 days and lists changes since the last run. With `--alert-drop`, it
writes an alert and exits with code 3 when a segment's clicks per day fall by your threshold or more:
```
python3 -m toolkit.run refresh \
  --days 28 --alert-drop 20
```

To run it every Monday at 08:00 with cron (`crontab -e`), one line:
```
0 8 * * 1 cd /path/to/web-data-toolkit && python3 -m toolkit.run refresh --days 28 --alert-drop 20
```

## Several sites at once

One config per site, all in one folder (for example `configs/`), then:
```
python3 -m toolkit.run portfolio overview \
  --configs configs \
  --start 2026-11-03 --end 2026-11-30
```

## Bing (experimental)

Set `SITE_URL` in `GSC-setup/basic_bing_pull.py` as the site is verified in Bing. The key comes from Bing Webmaster
Tools > Settings > API access and is never saved in a file. Then:
```
cd GSC-setup
BING_WEBMASTER_API_KEY=your-key python basic_bing_pull.py
cd ..
sqlite3 GSC-setup/gsc.db < queries/bing/bing_site_daily.sql
```
Bing reports queries and pages by week, so its reports use week dates.

## BigQuery

Set `"engine": "bigquery"`, `project` and `dataset` in the config, sign in once with `gcloud auth login` and use the
same commands. Every query is dry-run first and stops above `cost_limit_gb` (default 20GB). To see the size of a
playbook before running it:
```
python3 -m toolkit.run ask traffic_change \
  --start 2026-11-03 --end 2026-11-30 --estimate
```

## SQL to paste yourself

Print a report's SQL filled in from your config. Paste it into the `sqlite3` shell or the BigQuery console:
```
python3 -m toolkit.run sql contribution \
  --start 2026-11-03 --end 2026-11-30
```
Add `--engine bigquery` for the console. Pasted SQL returns the totals per period (`now` and `prev`). The per-day
values, shares and notes come from `run`. The standard reports in `queries/` can be run the same way, with the
property and BigQuery dates filled in:
```
python3 -m toolkit.run sqlfile queries/site/site_overview.sql
```

## History

Search Console's API keeps about 16 months. The bulk export starts when you set it up. Seasonality needs three
complete years in the window, so older history has to come from an earlier export. The toolkit cannot recreate it.

## Watch for changes

Alerts: the latest days against the same weekdays over recent weeks, scaled by how the same weeks moved last year.
An alert needs a fall of at least your threshold and a test beyond normal variation:
```
python3 -m toolkit.run alerts --end 2026-11-30 --alert-drop 20
```
Did a release, test, migration or update change anything? Each event in the timeline, the days after against the
days before, tested:
```
python3 -m toolkit.run impact --start 2026-09-01 --end 2026-11-30
```
Which URL patterns should the segments use? Your URL structure by impressions and how the current patterns cover it:
```
python3 -m toolkit.run run segment_helper \
  --start 2026-11-01 --end 2026-11-28
```
