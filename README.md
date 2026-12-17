# Search Console Stack

An open source, local first analytics toolkit for Google Search Console, built by Pete Dainty.

Collect, store and analyse your Google Search Console data using Python, SQLite, BigQuery and reusable SQL reports.

Designed for SEO practitioners, developers, data analysts and AI coding agents who want direct access to their search performance data without depending on third party SEO platforms or dedicated MCP servers.

## Why this exists

You don't necessarily need another MCP server, commercial SEO tool or API wrapper to give an AI agent access to your Google Search Console data.

By storing the data in a standard database and providing a set of reusable SQL queries, you can:

- Retain your own historical Search Console data.
- Analyse your data using conventional SQL.
- Give AI coding agents access to a local database.
- Inspect, modify and extend the reporting logic yourself.
- Reduce unnecessary API calls and external dependencies.
- Use the same underlying reporting approach across SQLite and BigQuery.

The SQL reports are intended as building blocks rather than a comprehensive SEO reporting platform. Use them directly, adapt them to your needs or build your own reports on top of them.

## Background and further reading

This project accompanies my article exploring different approaches to giving AI agents access to Google Search Console data:

[Three Ways to Connect AI Agents to Google Search Console Data — Pete Dainty](https://medium.com/@petedainty/three-ways-to-give-your-ai-agent-google-search-console-data-5b25c04136e7)

The article discusses third-party MCP servers, BigQuery integration and local-first data architectures.

## What you get

- A local SQLite database using a subset of Google's native Search Console BigQuery export schema.
- Python scripts for collecting data from the Google Search Console API and BigQuery bulk export.
- Site level and URL level SQL reports covering search performance, trends, ranking positions, CTR and period comparisons.
- Reusable SQL that can be adapted for SQLite and BigQuery.
- Instructions for AI coding agents in [AGENTS.md](AGENTS.md).
- Installation scripts for macOS, Linux and Windows.
- MIT-licensed source code that you can inspect, modify and extend.

## Use it with a coding agent

You can hand the whole setup to a coding agent (Claude Code, Codex, Cursor or similar). Point the agent at this
repository and tell it to follow `AGENTS.md`, for example:

> Clone https://github.com/heliacon/search-console-stack and follow AGENTS.md to set up my Search Console reports.

`AGENTS.md` gives the agent the steps in order: what to ask you, how to install, where your credentials go, how
to pull the data and how to run the reports on the local copy or in BigQuery. It also gives the rules the agent
must keep: read-only access, and no credentials or search data in any commit.

## How it works

```mermaid
flowchart TD
    A[Google Search Console API] --> B[Python API Pull Script]
    C[Search Console BigQuery Bulk Export] --> D[Python BigQuery Pull Script]
    B --> E[(Local SQLite Database)]
    D --> E
    E --> F[Reusable SQL Reports]
    C --> G[BigQuery SQL Reports]
    E --> H[AI Coding Agents]
    F --> I[SEO Analysis and Reporting]
    G --> I
    H --> I
```

The pull scripts write the same table names and column names that the Big Query
bulk export uses (`searchdata_site_impression` and `searchdata_url_impression`).
So the reports in `queries/` run on the local SQLite database and on the export
in BigQuery. Only two things change for Big Query:

- The table name gets the project and dataset prefix, for example
  `project.dataset.searchdata_url_impression`.
- The date functions change in the trend reports (`strftime` becomes `FORMAT_DATE`,
  and the weekly reports use `DATE_TRUNC`). Each of those reports
  has a comment with the exact change.

Use the API script to backfill up to 16 months of available history.
Then run the BigQuery script regularly if bulk export is configured.

Both scripts write to the same tables. For overlapping dates, BigQuery
data takes precedence: it replaces API data for the same day, and the
API script does not write over a day that BigQuery imported. BigQuery
bulk export generally provides more comprehensive data than the API.
A small `import_log` table records which source wrote each day;
`basic_check.py` shows the mix and any days with no data.

## Requirements

- A Google Search Console property that you own.
- For the Big Query path: the Search Console [bulk data export](https://support.google.com/webmasters/answer/12919192) set up for that property.
- Python 3.9 or later. The installer adds it if it is not present.

## Install

macOS and Linux:

```
./setup.sh
```

Windows (PowerShell):

```
.\setup.ps1
```

The installer makes sure Python is present, makes a local environment in
`.venv` and installs the Python packages. It is safe to run again. Add `--yes`
(or `-Yes` on Windows) to answer yes to every prompt, for an agent or an
unattended run.

## Credentials

Put your Google credentials in the `GSC-setup` folder:

- `service_account.json` for the service account method, or
- `client_secret.json` for the OAuth method.

The `.gitignore` file excludes these, the `token.json` file and the `*.db`
files. Never commit them.

## Your data

- **Where it is.** The pull scripts write your Search Console data
  to `GSC-setup/gsc.db` on your own machine. The scripts do not
  transmit the retrieved data to third party analytics services.
- **Who can read it.** Keep your database and credentials private.
  If you give an AI agent access to your database, its access and
  data handling depend on the agent and its configuration.
- **What is never committed.** `.gitignore` excludes the database, the credential files (`client_secret.json`,
  `service_account.json`, `credentials.json`, `token.json`), `.env` files and data exports (`*.csv`, `*.tsv`,
  `*.xlsx`, `*.parquet`).
- **The least access the scripts need.**
  - API path: the OAuth sign-in asks for Search Console **read-only** access (`webmasters.readonly`). Your Google
    account must be a user of the property.
  - BigQuery path: give the service account **BigQuery Data Viewer** on the export dataset and **BigQuery Job
    User** on the project. It needs nothing more.

## Get the data

1. Open `GSC-setup/basic_gsc_pull.py` (API) or `GSC-setup/basic_big_query_pull.py`
   (Big Query). Set the dates at the top, and `SITE_URL` (the property). For Big Query,
   also set `PROJECT` and `DATASET`. The Big Query script stops with an error if the export
   holds a different property.
2. Run a pull, then check the result:

   ```
   source .venv/bin/activate      # Windows: .\.venv\Scripts\Activate.ps1
   cd GSC-setup
   python basic_gsc_pull.py       # the API backfill
   python basic_check.py          # a summary of the database
   ```

## Run the reports

Each report in `queries/` has placeholders at the top. Edit them before you run
the report:

- `site_url` the property, for example `sc-domain:example.com`.
- The date range.
- For page-level reports, the `url` pattern, for example
  `https://example.com/blog/%`.

### On the local copy

Run a report against the local database with the `sqlite3` tool:

```
sqlite3 GSC-setup/gsc.db < queries/site/site_overview.sql
```

### Directly in BigQuery

If you have the Search Console bulk export, you can run the same reports in BigQuery without a local copy.

1. Open the BigQuery console in the project that holds the export. The export dataset is `searchconsole`
   unless you named it differently.
2. Paste the report and make two changes:
   - Give the table its full name in backticks:
     `` `your-project.searchconsole.searchdata_site_impression` ``
     (or `searchdata_url_impression` for page-level reports).
   - In the trend reports only, change the date function (`FORMAT_DATE`, or `DATE_TRUNC` for weekly). Each
     trend report has a comment with the
     exact change.
3. Keep the `data_date` filter. The export tables are partitioned by date, so the filter limits how much data
   the query reads, and so what it costs. BigQuery shows the amount before you run the query.

To run a report from the command line with the `bq` tool:

```
grep -v '^ *--' queries/site/site_overview.sql \
  | sed -E 's/(searchdata_[a-z_]+)/`your-project.searchconsole.\1`/' \
  | bq query --use_legacy_sql=false
```

The `grep` step removes the comment lines first: `bq` can read a line that starts with `--` as a flag.

`url_appearance_breakdown` runs in BigQuery only, because the local copy does not keep the search-appearance
columns.

## The reports

Site-level reports read `searchdata_site_impression`. Page-level reports read
`searchdata_url_impression`.

### Site-level (`queries/site/`)

| Report | What it shows |
|---|---|
| `site_overview` | The headline totals for a date range. |
| `site_top_queries` | The top queries by clicks. |
| `site_query_movers` | The queries with the largest rise or fall in clicks between two periods. |
| `site_ctr_opportunities` | The page-one queries with many impressions and a low CTR. |
| `site_striking_distance` | The queries at an average position of more than 10, up to 20, with many impressions. |
| `site_position_buckets` | The count of queries in each ranking band. |
| `site_search_type_breakdown` | The totals for each search type. |
| `site_device_breakdown` | The totals for each device. |
| `site_country_breakdown` | The totals for each country. |
| `trends/site_trend_daily` | The daily totals with a 7-day moving average. |
| `trends/site_trend_weekly` | The weekly totals, for weeks that start on Monday. |
| `trends/site_trend_monthly` | The monthly totals. |
| `trends/site_trend_yearly` | The yearly totals. |
| `comparisons/site_compare_wow` | Week over week totals. |
| `comparisons/site_compare_mom` | Month over month totals. |
| `comparisons/site_compare_yoy` | Year over year totals, for equal-length periods. |
| `comparisons/site_new_lost_queries` | The queries that went from no clicks to clicks (new), or from clicks to no clicks (lost), between two periods. |

### Page-level (`queries/url/`)

| Report | What it shows |
|---|---|
| `url_top_pages` | The top pages by clicks. |
| `url_queries_for_url` | The queries that bring traffic to a page or a folder. |
| `url_page_query_pairs` | The top page and query pairs by clicks. |
| `url_page_movers` | The pages with the largest rise or fall in clicks between two periods. |
| `url_striking_distance` | The page and query pairs at an average position of more than 10, up to 20, with many impressions. |
| `url_shared_queries` | The queries for which Google showed more than one of your pages. Look at the pages before you call it cannibalisation. |
| `url_discover_pages` | The Discover and Google News data for each page. |
| `url_device_breakdown` | The totals for each device for a page or a folder. |
| `url_country_breakdown` | The totals for each country for a page or a folder. |
| `url_appearance_breakdown` | The clicks and impressions for each search appearance. BigQuery only, see below. |
| `trends/url_trend_daily` | The daily totals for a page or a folder with a 7-day moving average. |
| `trends/url_trend_weekly` | The weekly totals for a page or a folder, for weeks that start on Monday. |
| `trends/url_trend_monthly` | The monthly totals for a page or a folder. |
| `trends/url_trend_yearly` | The yearly totals for a page or a folder. |
| `trends/url_footprint_trend` | The number of different queries and pages for each month, with complete clicks and impressions. |
| `comparisons/url_compare_wow` | Week over week totals for a page or a folder. |
| `comparisons/url_compare_mom` | Month over month totals for a page or a folder. |
| `comparisons/url_compare_yoy` | Year over year totals for a page or a folder, for equal-length periods. |
| `comparisons/url_new_lost_pages` | The pages that went from no clicks to clicks (new), or from clicks to no clicks (lost), between two periods. |

## Things to know about the data

- **API limitations.** The Search Console API does not guarantee the return of every data row. Anonymised queries, aggregation behaviour and API limits can affect reporting completeness.
- **BigQuery bulk export.** The bulk export provides more comprehensive data than the Search Analytics API, but remains subject to Google's privacy filtering and reporting rules.
- **Historical backfill.** The API can be used to populate available historical data. BigQuery exports can subsequently replace overlapping dates. Differences between these sources should be considered when comparing reporting periods.
- **SQL compatibility.** The reports share a common schema and reporting logic. Some syntax changes are required between SQLite and BigQuery.
- **Site level and URL level aggregation.** These datasets use different aggregation methods and should not be treated as interchangeable when calculating impressions, CTR or average position.

## Layout

```
AGENTS.md       step-by-step instructions for a coding agent
toolkit/        playbooks, named reports, the runner and the page renderer (SQLite or BigQuery)
skills/         portable skills: search-console-data, gsc-analysis, seo-diagnosis, search-charts
kb/             knowledge base for agents: glossary, worked example, mistakes
GSC-setup/      the pull scripts, the import log and the check script
tests/          regression tests on synthetic data
queries/site/   site-level reports (trends/ and comparisons/ inside)
queries/url/    page-level reports (trends/ and comparisons/ inside)
setup.sh        installer for macOS and Linux
setup.ps1       installer for Windows
requirements.txt the Python packages
```

## The analysis toolkit

`toolkit/` answers analysis questions the same way every time, on the local copy or directly on the BigQuery export.
Start from a **playbook**: a question maps to a fixed sequence of reports and fixed logic, and the result is a list of
findings with their numbers and sources, and the limits next to them.

```
cp toolkit/config.example.json toolkit/config.json      # fill in once per site (gitignored)
python3 -m toolkit.run playbooks                         # the questions each playbook answers
python3 -m toolkit.run ask traffic_change --start 2026-11-03 --end 2026-11-30
python3 -m toolkit.run render runs/<folder>              # report.html with charts and tables
```

| Playbook | Answers |
|---|---|
| `traffic_change` | why clicks went up or down: brand vs non-brand, segments, impressions vs click rate, reach, outlier days with a sensitivity check, Google updates in the window, last year's same change |
| `update_impact` | whether a Google update coincided with a change: weekly trend with update bands, each update window against the days before it, top pages |
| `yoy_health` | against the same weekdays last year: monthly series, brand split, segments, seasonality across three years |
| `visibility` | whether the site shows for fewer pages and searches, against the previous period and last year |

The named reports behind them (`python3 -m toolkit.run list`) run on their own too: `overview` (cross-checks both
tables), `contribution`, `query_classes`, `reach`, `outlier_days`, `outlier_drivers`, `weekly`, `update_windows`,
`yoy_monthly`, `seasonality`. Other commands: `sqlfile` runs a standard `queries/` report with the property filled in
and the SQLite date functions translated for BigQuery; `record` and `check` keep known periods and flag changed totals;
`refresh` runs the standard set on the latest data and lists the changes since the last refresh.

The rules it applies: one search type (default `WEB`) stated on every result; per-day values over the days with data;
year over year 364 days back so weekdays match; outlier days excluded only when named; anonymised queries kept in
totals; Google updates reported as timing, not cause. On BigQuery it dry-runs every query, stops above
`cost_limit_gb` (default 20 GB) and sets BigQuery's own byte cap. Each run is saved in `runs/` (gitignored).

### Skills and knowledge base for agents

The knowledge behind the toolkit is also written as portable skills in `skills/`, usable with any tool:

| Skill | Holds |
|---|---|
| `search-console-data` | what the numbers are: tables, position maths, anonymised queries, API vs export, breaks |
| `gsc-analysis` | how to run a question: playbook first, then reports, then SQL; setup questions; reporting |
| `seo-diagnosis` | how to interpret a change, and the evidence each explanation needs |
| `search-charts` | which chart answers which question, a validated palette, chart rules for search data |

To use them in Claude Code, link or copy each folder into `~/.claude/skills/`. `kb/` is a short reading list for
agents: a glossary, a worked example with a good and a bad answer, and the analysis mistakes to avoid.

## Tests

The tests use synthetic data and need only Python. They run every local report, check the
reports' edge cases (zero-click changes, weeks across a year end, positions near 10 and 20,
anonymised rows) and run both pull scripts with fake Google clients:

```
python3 -m unittest discover tests
```

## Author

Created and maintained by **Pete Dainty**, software developer, search engine architect and independent technical SEO researcher.

Former Senior Director, Search Architect at eBay and Global Head of SEO at eBay and Hotels.com (Expedia Group). Named co-inventor on two US patents covering network address management and URL standardisation technology.

[![ORCID](https://img.shields.io/badge/ORCID-0009--0009--1796--5064-A6CE39?logo=orcid&logoColor=white)](https://orcid.org/0009-0009-1796-5064)

### Further reading

- [Three Ways to Connect AI Agents to Google Search Console Data](https://medium.com/@petedainty/three-ways-to-give-your-ai-agent-google-search-console-data-5b25c04136e7) — accompanying article explaining the architectural approaches and trade-offs.
- [Medium — Research and articles](https://medium.com/@petedainty/about)
- [LinkedIn — Professional background](https://www.linkedin.com/in/petedainty/)
- [GitHub — Software and research projects](https://github.com/heliacon)

## Citation

If you use Search Console Stack in your research, articles, presentations or software projects, please consider citing it.

See [CITATION.cff](CITATION.cff) for citation metadata.

## Licence

MIT. See [LICENSE](LICENSE).
