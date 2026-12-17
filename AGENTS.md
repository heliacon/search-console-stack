# Instructions for coding agents

These are the steps to set up the Search Console Stack for a user. Follow them in order. The README explains the
same steps for a person.

## Rules you must keep

- **Read-only access.** Use only the access the scripts ask for: Search Console read-only for the API path;
  BigQuery Data Viewer and BigQuery Job User for the BigQuery path. Do not ask for more.
- **No secrets and no data in commits.** Never commit, paste or print the contents of `client_secret.json`,
  `service_account.json`, `credentials.json`, `token.json`, `.env` files, `gsc.db` or any data export. The
  `.gitignore` file excludes them. Do not change it to include them.
- **The user supplies credentials.** Do not create Google credentials, projects or service accounts for the
  user unless they ask you to. Tell them where the file goes and wait for them to put it there.
- **Keep the data local.** Do not upload `gsc.db`, query results or exports to any service.
- **Ask, do not guess,** for the property, the path and the dates.

## Step 1: ask the user

Ask these questions before you change anything:

1. Which Search Console property? For example `sc-domain:example.com` or `https://www.example.com/`.
2. Which path?
   - **API**: pulls up to about 16 months of history into a local database. It needs no BigQuery.
   - **BigQuery to local**: copies the bulk export into the same local database each day. It needs the Search
     Console bulk export to be set up.
   - **BigQuery only**: runs the reports directly on the export. Nothing is stored locally.
   - Many users do API first (the history), then BigQuery to local each day.
3. Which credential method? OAuth (`client_secret.json`) for the API path, or a service account
   (`service_account.json`) for the API or BigQuery paths.
4. For BigQuery: the Google Cloud project ID and the export dataset name (`searchconsole` by default).
5. Which date range for the first pull?

## Step 2: install

macOS and Linux:

```
./setup.sh --yes
```

Windows (PowerShell):

```
.\setup.ps1 -Yes
```

This makes the `.venv` environment and installs the packages in `requirements.txt`. It is safe to run again.
Skip this step for the BigQuery-only path.

## Step 3: credentials

Ask the user to put their credential file in `GSC-setup/`:

- `client_secret.json` for OAuth, or
- `service_account.json` for a service account.

Confirm the file exists. Do not open it. For OAuth, the first run opens a browser for the user to sign in and
writes `token.json`.

## Step 4: get the data (API and BigQuery-to-local paths)

1. In `GSC-setup/basic_gsc_pull.py` (API), set `SITE_URL` and the dates at the top of the file. In
   `GSC-setup/basic_big_query_pull.py` (BigQuery), set `PROJECT`, `DATASET`, `SITE_URL` (the property the
   export belongs to) and the dates.
2. Run the pull, then the check:

   ```
   source .venv/bin/activate
   cd GSC-setup
   python basic_gsc_pull.py
   python basic_check.py
   ```

   On Windows, activate with `.\.venv\Scripts\Activate.ps1`. Use `basic_big_query_pull.py` for BigQuery.
3. Report the check's summary to the user: the date range, the row counts and the properties in the database.
   If a table is empty, say so. Do not report success without that summary.

## Step 5: run the reports

Each report in `queries/` has placeholders at the top: `site_url`, the date range and, for page-level reports,
a `url` pattern. Copy the report, replace the placeholders with the user's values, then run it.

On the local copy:

```
sqlite3 GSC-setup/gsc.db < queries/site/site_overview.sql
```

In BigQuery: give the table its full name in backticks, for example
`` `your-project.searchconsole.searchdata_site_impression` ``, and in the trend reports change the date function
(`FORMAT_DATE`, or `DATE_TRUNC` for weekly; each trend report has a comment with the exact change). Keep the `data_date` filter, because it
limits how much data the query reads. With the `bq` tool:

```
grep -v '^ *--' queries/site/site_overview.sql \
  | sed -E 's/(searchdata_[a-z_]+)/`your-project.searchconsole.\1`/' \
  | bq query --use_legacy_sql=false
```

`url_appearance_breakdown` runs in BigQuery only.

## Step 5b: answer analysis questions with the toolkit

Before the first analysis, read `kb/README.md` (a short reading list: glossary, a worked example, mistakes to avoid).

Use the toolkit for any question about the data: "why did traffic drop", "brand or non-brand", "did the update hit
us", "how are we doing against last year", "are we showing for fewer pages". Do not write your own SQL for these. The
order of preference is:

1. **A playbook** (`python3 -m toolkit.run playbooks`): a fixed sequence of reports with fixed logic. It writes
   numbered findings with their numbers and sources, and the limits, so the same question gets the same analysis.
2. **A named report** (`python3 -m toolkit.run list`) when the question is narrower than a playbook.
3. **A standard `queries/` report** through `sqlfile` (it fills in the property and translates the dates for BigQuery).
4. **Custom SQL** only when nothing above fits. Say so to the user at that point, save it under `queries/custom/` with
   a header (question, date, parameters), and keep the same rules (per day, one search type, 364-day year over year).

### Set up the config once (ask the user, do not guess)

Copy `toolkit/config.example.json` to `toolkit/config.json` (it is gitignored), then ask:

1. **Engine:** the local copy (`"engine": "sqlite"`) or BigQuery directly (`"bigquery"`, with `project` and `dataset`).
2. **Property** (`site_url`) exactly as it appears in the data, and the **host** (for example `www.example.com`).
3. **Brand pattern** (`query_classes.brand_regex`): the brand name, its variants and common misspellings as one
   regular expression. Matching ignores case. Without it, brand queries count as non-brand (the playbooks say so).
4. **Page segments:** show the user the default URL-depth patterns and ask which URL patterns match their page types
   (for example `/blog/`, `/product/`, `/category/`). Segments apply in order; the first match wins.
5. **Site events and known breaks:** migrations, redesigns, launches, tracking changes, with dates (`site_events`,
   `known_breaks`). They label trends and appear in the limits.
6. **Search type** (default `WEB`) and the **cost limit** on BigQuery (`cost_limit_gb`, default 20).

Then run `python3 -m toolkit.run run overview --start <28 days ago> --end <latest day>` and check the cross-check note
says `ok`. Record a **closed** known period for later checks, one that ended at least a week ago (the newest days can
still change): `python3 -m toolkit.run record --start ... --end ... --label ...`.

### Route the question to a playbook

| The user asks | Run |
|---|---|
| Why did clicks drop or rise? What drove the change? What happened last month? | `ask traffic_change --start --end` (add `--compare yoy` for against last year) |
| Did a Google update hit us? What changed during the update? | `ask update_impact --start --end` (a range that includes the update and a few weeks before it) |
| How are we doing against last year? Is it seasonal? | `ask yoy_health --start --end` |
| Are we showing for fewer pages or searches? | `ask visibility --start --end` |
| What happened on one day? | `run outlier_days`, then `run outlier_drivers --day YYYY-MM-DD` |

All commands are `python3 -m toolkit.run ...` from the repository root. Add `--json` to read results as JSON.

### Read and report the results

- `ask` writes `runs/<time>_ask-<playbook>/FINDINGS.md` and `findings.json`: numbered findings, each with its source
  report, then the limits. Lead with the findings in that order; keep the numbers and units exactly as written.
- Give the limits next to the headline, not at the end. Every number carries its dates, search type and source.
- `python3 -m toolkit.run render runs/<folder>` makes `report.html` (charts with tables). Offer it to the user.
- Before reporting new numbers for a site you have reported on before, run `python3 -m toolkit.run check`. If a known
  period changed, stop and find out why (a re-import, a revised export, a broken pull).
- For a regular routine, `python3 -m toolkit.run refresh` runs the standard set on the latest data and lists the
  changes since the last refresh.

### Rules that stop wrong conclusions

- A Google update inside the window is **timing, not cause**. Say a cause only after `update_impact` shows which pages
  and queries moved inside the rollout window, and say where the update dates came from.
- **Seasonality needs three comparable years.** With fewer, say it cannot be settled.
- **Outlier days** are excluded only when the user names the cause. Show the figures with and without them (the
  `traffic_change` playbook does this).
- **Impressions versus click rate:** say which part of a click change comes from each (the playbooks split it).
- **Reach:** before saying visibility is unchanged, check `reach`; flat impressions can hide a shrinking footprint.
- **Known breaks:** average position before October 2025 is not comparable with later months.
- If new data contradicts something you said earlier, say what changed and correct it.

## Step 6: hand back

Tell the user:

- where the database is (`GSC-setup/gsc.db`) and the date range it holds;
- which reports you ran and where their output is;
- the command to refresh the data next time.

The list of reports and what each one answers is in the README, under "The reports".
