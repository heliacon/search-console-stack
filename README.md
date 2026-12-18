# Web Data Toolkit

An open source, local first analytics toolkit for Google Search Console, built by Pete Dainty.

Collect, store and analyse your Google Search Console data using Python, SQLite, BigQuery and reusable SQL reports.

For SEO practitioners, developers, data analysts and AI coding agents who want direct access to their search performance data without a third party SEO platform or a dedicated MCP server.

## Install with your coding agent

Use a coding agent that runs on your own computer, such as [Claude Code](https://code.claude.com/docs/en/overview) in
the terminal or the [Claude desktop app](https://claude.com/download), [Codex](https://github.com/openai/codex) or
[Cursor](https://cursor.com/download). A desktop agent keeps your Search Console data and credentials on your machine.
The OAuth sign-in opens a browser there. Avoid cloud and browser agents for this toolkit.
[Quick start](docs/quick-start.md#with-a-coding-agent) explains the choice.

Open the agent in the folder you want the toolkit in and paste this:

```
Install the Web Data Toolkit from https://github.com/heliacon/web-data-toolkit.
Clone it, read AGENTS.md and follow its steps in order. They start by asking
me for my Search Console property, the data path, the credential method and
the dates, then check the install on demo data. Do not guess my answers.
Do not create Google credentials or projects for me. Tell me where the
credential file goes and wait for me to put it there.
Keep my data on this machine. Never commit credentials or data.
When my data is in, run the overview report for the last 28 days and
show me the cross-check note. Then start the dashboard with
python3 -m toolkit.run dashboard --serve and give me its address.
Do not open a browser.
```

[AGENTS.md](AGENTS.md) gives the agent the steps in order and the rules it must keep. After that, the
[prompt library](docs/prompts.md) has prompts for the questions you will ask.

## Docs

- [Quick start](docs/quick-start.md): try it on demo data in 2 minutes, then connect your own property.
- [Tutorial](docs/tutorial.md): diagnose a drop step by step, on data you can check.
- [Prompt library](docs/prompts.md): prompts for set-up, questions and routines.
- [Credentials](docs/credentials.md): Google access for each path, step by step.
- [Questions it answers](docs/questions.md): each common question and the report that answers it.
- [Ways to run it](docs/ways-to-run.md): local database, BigQuery with the CLI or through MCP, the toolkit's own MCP
  server and local models.
- [All docs](docs/README.md).

## Why this exists

You may not need another MCP server, commercial SEO tool or API wrapper to give an AI agent your Google Search Console data.

With the data in a standard database and a set of reusable SQL queries, you can:

- Retain your own historical Search Console data.
- Analyse your data using conventional SQL.
- Give AI coding agents access to a local database.
- Inspect, modify and extend the reporting logic yourself.
- Make fewer API calls and depend on fewer outside services.
- Use the same reports on SQLite and BigQuery.

The SQL reports are building blocks, not a full SEO reporting platform. Use them as they are, adapt them or build your own reports on top of them.

## Background and further reading

Companion article for this toolkit: [Welcome to my free all-you-can-eat SQL buffet for Google Search Console](https://medium.com/@petedainty/welcome-to-my-free-all-you-can-eat-sql-buffet-for-google-search-console-4e4ee981d1d5)

This project also goes with my article on ways to give AI agents access to Google Search Console data:

[Three Ways to Connect AI Agents to Google Search Console Data](https://medium.com/@petedainty/three-ways-to-give-your-ai-agent-google-search-console-data-5b25c04136e7)

It covers third-party MCP servers, BigQuery and local-first data.

## What you get

- A local SQLite database using a subset of Google's native Search Console BigQuery export schema.
- Python scripts for collecting data from the Google Search Console API and BigQuery bulk export.
- Site level and URL level SQL reports covering search performance, trends, ranking positions, CTR and period comparisons.
- Reusable SQL that can be adapted for SQLite and BigQuery.
- A dashboard of the latest numbers, served on your own machine from the local database or BigQuery.
- Instructions for AI coding agents in [AGENTS.md](AGENTS.md).
- Installation scripts for macOS, Linux and Windows.
- Source code under the MIT licence.

## How it works

```mermaid
sequenceDiagram
    autonumber
    participant You as You or an agent
    participant TK as Toolkit
    participant Pull as Pull scripts
    participant DB as SQLite database
    participant API as Search Console API
    participant BQ as BigQuery bulk export
    You->>Pull: Pull the data
    Pull->>API: Request daily rows (up to 16 months)
    API-->>Pull: Clicks, impressions, CTR, position
    Pull->>BQ: Read the export tables
    BQ-->>Pull: Daily rows
    Pull->>DB: Store them under the export's table names
    You->>TK: Ask a question, by command or MCP server
    loop Each report in the playbook
        alt engine sqlite
            TK->>DB: Run the SQL
            DB-->>TK: Rows
        else engine bigquery
            TK->>BQ: Run the same SQL on the export
            BQ-->>TK: Rows
        end
    end
    TK-->>You: Findings with sources and limits, report.html with charts
    You->>TK: dashboard --serve
    TK->>DB: Rebuild the latest 28 days when opened (or BigQuery)
    TK-->>You: Dashboard on 127.0.0.1
```

The pull scripts write the same table and column names as the BigQuery
bulk export (`searchdata_site_impression` and `searchdata_url_impression`).
So the reports in `queries/` run on the local SQLite database and on the export
in BigQuery. Only two things change for BigQuery:

- The table name gets the project and dataset prefix, for example
  `project.dataset.searchdata_url_impression`.
- The date functions change in the trend reports: `strftime` becomes `FORMAT_DATE`
  and the weekly reports use `DATE_TRUNC`. Each of those reports
  has a comment with the exact change.

Use the API script to backfill up to 16 months of history.
If bulk export is set up, then run the BigQuery script regularly.

Both scripts write to the same tables. For overlapping dates, BigQuery
data takes precedence: it replaces API data for the same day. The
API script does not write over a day that BigQuery imported. The bulk
export usually has more complete data than the API.
A small `import_log` table records which source wrote each day.
`basic_check.py` shows the mix and any days with no data.

## Requirements

- A Google Search Console property that you own.
- For the BigQuery path: the Search Console [bulk data export](https://support.google.com/webmasters/answer/12919192) set up for that property.
- Python 3.10 or later. The installer adds it if it is not present. The `python3` that comes with macOS is 3.9:
  run `./setup.sh`, then `source .venv/bin/activate`, so `python3` is the newer one.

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
`.venv` and installs the Python packages. It is safe to run again. Add `--yes`,
or `-Yes` on Windows, to answer yes to every prompt for an agent or an
unattended run.

## Credentials

Put your Google credentials in the `GSC-setup` folder:

- `service_account.json` for the service account method, or
- `client_secret.json` for the OAuth method.

The `.gitignore` file excludes these, the `token.json` file and the `*.db`
files. Never commit them.

## Bing Webmaster Tools (experimental)

`GSC-setup/basic_bing_pull.py` pulls Bing data into the same local database, into tables of its own, because Bing
reports differently: site totals by day (`bing_site_daily`), queries and pages by week (`bing_query_weekly`,
`bing_page_weekly`), two position measures of its own and no CTR, which is computed instead. It needs an API key from Bing Webmaster
Tools, under Settings > API access, in `BING_WEBMASTER_API_KEY`. Reports for the local copy are in `queries/bing/`. The stub follows
Microsoft's documentation and is tested on responses in that format. It has not yet been run against the live API.

## Your data

- **Where it is.** The pull scripts write your Search Console data
  to `GSC-setup/gsc.db` on your own machine. The scripts do not
  send it to any third party analytics service.
- **Who can read it.** Keep your database and credentials private.
  If you give an AI agent access to your database, what it does with
  the data depends on the agent and how it is set up.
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
   (BigQuery). Set the dates and `SITE_URL`, the property, at the top. For OAuth, also set
   `AUTH_METHOD = "oauth"`. The default is `"service_account"`. For BigQuery,
   also set `PROJECT` and `DATASET`. The BigQuery script stops with an error if the export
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
   - In the trend reports only, change the date function to `FORMAT_DATE`, or `DATE_TRUNC` for weekly. Each
     trend report has a comment with the exact change.
3. Keep the `data_date` filter. The export tables are partitioned by date, so the filter limits how much data
   the query reads and so what it costs. BigQuery shows the amount before you run the query.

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

- **API limits.** The Search Console API does not return every row. Anonymised queries, aggregation and API limits can leave reports incomplete.
- **BigQuery bulk export.** The export has more complete data than the Search Analytics API. Google's privacy filtering and reporting rules still apply to it.
- **Historical backfill.** The API fills in past data. The BigQuery export can then replace overlapping dates. Allow for the differences between the two sources when you compare periods.
- **SQL compatibility.** The reports share one schema and the same logic. Some syntax changes between SQLite and BigQuery.
- **Site level and URL level aggregation.** The two tables aggregate differently. Do not treat them as interchangeable when you calculate impressions, CTR or average position.

## Layout

```
AGENTS.md       step-by-step instructions for a coding agent
RUNBOOK.md      copy-paste commands for running the analyses yourself
docs/           quick start, tutorial on the demo data, prompt library
toolkit/        playbooks, named reports, the runner, the page renderer and the demo data (SQLite or BigQuery)
skills/         portable skills: search-console-data, gsc-analysis, seo-diagnosis, search-stats, search-charts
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
Start from a **playbook**: a question maps to a fixed sequence of reports and fixed logic. The result is a list of
findings with their numbers and sources, with the limits next to them.

```
cp toolkit/config.example.json toolkit/config.json      # fill in once per site (gitignored)
python3 -m toolkit.run playbooks                         # the questions each playbook answers
python3 -m toolkit.run ask traffic_change --start 2026-11-03 --end 2026-11-30
python3 -m toolkit.run render runs/<folder>              # report.html with charts, tables and chart data
python3 -m toolkit.run dashboard --serve                 # the latest numbers at http://127.0.0.1:8765/
```

These use `toolkit/config.json`. To try them on the demo data first, run `python3 -m toolkit.demo`, then add
`--config demo/config.json` to each command.

| Playbook | Answers |
|---|---|
| `diagnose` | is the change real, where and when: tested level by level, weekday-matched, segments Holm-adjusted, the day the step started |
| `traffic_change` | why clicks went up or down: brand vs non-brand, segments, impressions vs click rate, reach, outlier days with a sensitivity check, Google updates in the window, last year's same change |
| `update_impact` | whether a Google update coincided with a change: weekly trend with update bands, each update window against the days before it, top pages |
| `yoy_health` | against the same weekdays last year: monthly series, brand split, segments, seasonality across three years |
| `visibility` | whether the site shows for fewer pages and searches, against the previous period and last year |

The named reports behind them (`python3 -m toolkit.run list`) run on their own too: `overview` (cross-checks both
tables), `contribution`, `query_classes`, `ctr_drivers` (click-rate change split into position mix and click rate at
the same position), `reach`, `page_lifecycle`, `outlier_days`, `outlier_drivers`, `weekly`, `update_windows`,
`update_drivers` (movers inside each update window, with a control period before it), `yoy_monthly`, `seasonality`,
`brand_helper`, `devices`, `countries` and `appearance` (change by search appearance). `appearance` runs on BigQuery
only and its rows overlap. It reads the export's `is_*` columns as they are on the day, so new appearance types are
included without a code change.

Other commands:

- `sqlfile` runs a standard `queries/` report with the property filled in and the SQLite date functions translated
  for BigQuery.
- `record` and `check` keep known periods and flag changed totals.
- `pack` puts a run's results and the reporting rules in one Markdown file to upload to a chat app.
- `toolkit/mcp_server.py` gives an MCP client the read-only commands as tools. See
  [ways to run it](docs/ways-to-run.md).
- `refresh` runs the standard set on the latest data and lists the changes since the last refresh. With
  `--alert-drop`, it alerts at your threshold.
- `portfolio` runs one report across several sites' configs.
- `event add` keeps the site timeline.
- `events sync` checks Google update dates against the Search Status Dashboard.
- `ask --estimate` gives a playbook's BigQuery size before it runs.

**Run it yourself:** `RUNBOOK.md` has a copy-paste block for every question. No agent is needed and everything works
on the local SQLite copy.

The rules it applies:

- One search type, `WEB` by default, stated on every result.
- Per-day values over the days with data.
- Year over year 364 days back, so weekdays match.
- Outlier days excluded only when named.
- Anonymised queries kept in totals.
- Google updates reported as timing, not cause.

On BigQuery it dry-runs every query, stops above `cost_limit_gb` (default 20GB) and sets BigQuery's own byte cap. Each run is saved in `runs/` (gitignored).

### Skills and knowledge base for agents

The knowledge behind the toolkit is also written as portable skills in `skills/`, usable with any tool:

| Skill | Holds |
|---|---|
| `search-console-data` | what the numbers are: tables, position maths, anonymised queries, API vs export, breaks |
| `gsc-analysis` | how to run a question (playbook first, then reports, then SQL), setup questions, reporting |
| `seo-diagnosis` | how to interpret a change and the evidence each explanation needs |
| `search-stats` | which test for which question on daily search data: weekday-matched, by day, Holm for many segments |
| `search-charts` | which chart answers which question, a validated palette, chart rules for search data |

To use them in Claude Code, link or copy each folder into `~/.claude/skills/`. `kb/` is a short reading list for
agents: a glossary, a worked example with a good and a bad answer and the analysis mistakes to avoid.

## Tests

The tests use synthetic data and need only Python. They run every local report, check the
reports' edge cases and run both pull scripts with fake Google clients. The edge cases are zero-click changes, weeks
across a year end, positions near 10 and 20 and anonymised rows. To run them:

```
python3 -m unittest discover tests
```

## Author

Created and maintained by **Pete Dainty**, software developer, search engine architect and independent technical SEO researcher.

Former Senior Director, Search Architect at eBay and Global Head of SEO at eBay and Hotels.com (Expedia Group). Named co-inventor on two US patents covering network address management and URL standardisation technology.

[![ORCID](https://img.shields.io/badge/ORCID-0009--0009--1796--5064-A6CE39?logo=orcid&logoColor=white)](https://orcid.org/0009-0009-1796-5064)

### Further reading

- [Welcome to my free all-you-can-eat SQL buffet for Google Search Console](https://medium.com/@petedainty/welcome-to-my-free-all-you-can-eat-sql-buffet-for-google-search-console-4e4ee981d1d5): the companion article for this toolkit.
- [Three Ways to Connect AI Agents to Google Search Console Data](https://medium.com/@petedainty/three-ways-to-give-your-ai-agent-google-search-console-data-5b25c04136e7): the approaches to giving agents Search Console data and their trade-offs.
- [Medium: research and articles](https://medium.com/@petedainty/about)
- [LinkedIn: professional background](https://www.linkedin.com/in/petedainty/)
- [GitHub: software and research projects](https://github.com/heliacon)

## Citation

If you use the Web Data Toolkit in research, articles, presentations or software, please cite it.
[CITATION.cff](CITATION.cff) has the citation metadata.

## Licence

MIT. See [LICENSE](LICENSE).
