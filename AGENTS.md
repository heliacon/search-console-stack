# Instructions for coding agents

These are the steps to set up the Web Data Toolkit for a user. Follow them in order. The README explains the
same steps for a person.

## Rules you must keep

- **Read-only access.** Use only the access the scripts ask for: Search Console read-only for the API path,
  BigQuery Data Viewer and BigQuery Job User for the BigQuery path. Do not ask for more.
- **No secrets and no data in commits.** Never commit, paste or print the contents of `client_secret.json`,
  `service_account.json`, `credentials.json`, `token.json`, `.env` files, `gsc.db` or any data export. The
  `.gitignore` file excludes them. Do not change it to include them.
- **The user supplies credentials.** Do not create Google credentials, projects or service accounts for the
  user unless they ask you to. Tell them where the file goes and wait for them to put it there.
- **Keep the data local.** Do not upload `gsc.db`, query results or exports to any service. `pack` writes a file
  for the user to share with an agent that has no data access: the user decides where it goes, never you. Offer
  `--redact-queries`.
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

Then check that the toolkit runs, before you touch the user's data. It needs Python 3.10 or later: activate the
environment first (`source .venv/bin/activate`, Windows `.\.venv\Scripts\Activate.ps1`), because the `python3`
that comes with macOS is 3.9.

```
python3 -m toolkit.demo
python3 -m toolkit.run ask diagnose --start 2026-11-10 --end 2026-11-30 --config demo/config.json
```

The diagnosis should find a step on 2026-11-10. The demo data is made up. Never report it as the user's.

## Step 3: credentials

Ask the user to put their credential file in `GSC-setup/`:

- `client_secret.json` for OAuth, or
- `service_account.json` for a service account.

Confirm the file exists. Do not open it. For OAuth, the first run opens a browser for the user to sign in and
writes `token.json`.

## Step 4: get the data (API and BigQuery-to-local paths)

1. In `GSC-setup/basic_gsc_pull.py` (API), set `SITE_URL`, the dates and `AUTH_METHOD` at the top of the file.
   `AUTH_METHOD` is `"oauth"` for `client_secret.json` or `"service_account"` (the default) for `service_account.json`. In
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
`` `your-project.searchconsole.searchdata_site_impression` ``. In the trend reports, change the date function to
`FORMAT_DATE`, or `DATE_TRUNC` for weekly. Each trend report has a comment with the exact change. Keep the
`data_date` filter, because it limits how much data the query reads. With the `bq` tool:

```
grep -v '^ *--' queries/site/site_overview.sql \
  | sed -E 's/(searchdata_[a-z_]+)/`your-project.searchconsole.\1`/' \
  | bq query --use_legacy_sql=false
```

`url_appearance_breakdown` runs in BigQuery only.

## Step 5b: answer analysis questions with the toolkit

Before the first analysis, read `kb/README.md` (a short reading list: glossary, a worked example, mistakes to avoid,
the answer contract). Before interpreting a change, follow the triage checklist in `skills/seo-diagnosis/SKILL.md`.

Use the toolkit for any question about the data: "why did traffic drop", "brand or non-brand", "did the update hit
us", "how are we doing against last year", "are we showing for fewer pages". Do not write your own SQL for these. The
order of preference is:

1. **A playbook** (`python3 -m toolkit.run playbooks`): a fixed sequence of reports with fixed logic. It writes
   numbered findings with their numbers, sources and limits, so the same question gets the same analysis.
2. **A named report** (`python3 -m toolkit.run list`) when the question is narrower than a playbook.
3. **A standard `queries/` report** through `sqlfile` (it fills in the property and translates the dates for BigQuery).
4. **Custom SQL** only when nothing above fits. Say so to the user at that point, save it under `queries/custom/` with
   a header (question, date, parameters). Keep the same rules: per day, one search type, 364-day year over year.

### Set up the config once (ask the user, do not guess)

Copy `toolkit/config.example.json` to `toolkit/config.json` (it is gitignored), then ask:

1. **Engine:** the local copy (`"engine": "sqlite"`) or BigQuery directly (`"bigquery"`, with `project` and `dataset`).
2. **Property** (`site_url`) exactly as it appears in the data and the **host**, for example `www.example.com`.
3. **Brand pattern** (`query_classes.brand_regex`): the brand name, its variants and common misspellings as one
   regular expression. Matching ignores case. Without it, brand queries count as non-brand (the playbooks say so).
4. **Page segments:** show the user the default URL-depth patterns and ask which URL patterns match their page types
   (for example `/blog/`, `/product/`, `/category/`). Segments apply in order. The first match wins.
5. **Site events and known breaks:** migrations, redesigns, launches, tracking changes, with dates (`site_events`,
   `known_breaks`). They label trends and appear in the limits.
6. **Search type** (default `WEB`) and the **cost limit** on BigQuery (`cost_limit_gb`, default 20).

Then run `python3 -m toolkit.run run overview --start <28 days ago> --end <latest day>` and check the cross-check note
says `ok`. Record a **closed** known period for later checks, one that ended at least a week ago (the newest days can
still change): `python3 -m toolkit.run record --start ... --end ... --label ...`.

### Route the question to a playbook

The full map from a question to a command is `docs/questions.md`. The rows below are the common questions.

| The user asks | Run |
|---|---|
| Is this change real? When did it start? Where exactly did we lose? | `ask diagnose --start --end` (tests each level; goes deeper only where the change is real) |
| Why did clicks drop or rise? What drove the change? What happened last month? | `ask traffic_change --start --end` (add `--compare yoy` for against last year) |
| Did a Google update hit us? What changed during the update? | `ask update_impact --start --end` (a range that includes the update and a few weeks before it) |
| How are we doing against last year? Is it seasonal? | `ask yoy_health --start --end` |
| Are we showing for fewer pages or searches? | `ask visibility --start --end` |
| What happened on one day? | `run outlier_drivers --day YYYY-MM-DD --start --end` (the range is the days to compare it with); to find odd days first, `run outlier_days --start --end` |
| Why did click rate fall: ranking or presentation? | `run ctr_drivers --start --end` |
| Did click rate fall because of a device shift or a rich-result change? | `run devices`; `run appearance` (BigQuery only; rows overlap, never add them up) |
| Is the brand pattern right? | `run brand_helper --start --end`; show the user the flagged queries, never change the pattern yourself |
| Are the latest days unusual for this time of year? | `alerts --end <latest day> --alert-drop N` (N is the user's threshold; never pick it yourself) |
| Which URL patterns should the segments use? | `run segment_helper --start --end`; propose patterns, change the config only when the user agrees |

All commands are `python3 -m toolkit.run ...` from the repository root. They read `toolkit/config.json`; add
`--config <file>` for another config. Add `--json` to read results as JSON.
`ask` takes a playbook (`playbooks` lists them). `run` takes a report (`list` lists them). Use the dates the user
gives exactly for the period they ask about. When they name months, start on the first day of the first month.
`update_impact` is the exception: give it the user's period plus a few weeks before the update, and say so.
When a question matches several rows, run `diagnose` or `traffic_change` first, then `update_impact` if a Google
update is part of the question.

### Read and report the results

- `ask` writes `runs/<time>_ask-<playbook>/FINDINGS.md` and `findings.json`: numbered findings, each with its source
  report, then the limits. Lead with the findings in that order. Keep the numbers and units exactly as written.
- Do not compute new percentages, shares or differences from the findings. If the user needs a number the findings do
  not give, run the report that gives it. When a finding gives a figure with and without outlier days, give both.
- Every answer meets the answer contract (`kb/answer-contract.md`): the headline per day with both periods' dates, the
  comparison, the search type and the report or table it came from. The limits sit beside the headline. Figures with
  and without outlier days when the findings give both. Updates as timing, not cause. Numbers only from the findings.
  Checks this data cannot make (page indexing, crawl stats, security issues, manual actions, Google Trends) are listed
  as not checked.
- Give the limits next to the headline, not at the end. Every number carries its dates, search type and source.
- `python3 -m toolkit.run render runs/<folder>` makes `report.html` (charts with tables). Offer it to the user.
- For the latest numbers at a glance, offer `python3 -m toolkit.run dashboard --serve` (a page at http://127.0.0.1:8765/
  that reads the data again when opened; Ctrl+C stops it, and a server you started in the background stops when you
  end its process). Do not open a browser for the user. `dashboard` without
  `--serve` writes `dashboard.html` once. The dashboard shows numbers, not findings: answer questions with a playbook.
- `python3 -m toolkit.run pack runs/<folder>` makes `PACK.md`: the results and the reporting rules in one file, for
  the user to upload to a chat app or cloud agent. `--redact-queries` writes `PACK-redacted.md` instead: query text
  replaced by labels and no SQL.
- Before reporting new numbers for a site you have reported on before, run `python3 -m toolkit.run check`. If a known
  period changed, stop and find out why (a re-import, a revised export, a broken pull).
- For a regular routine, `python3 -m toolkit.run refresh` runs the standard set on the latest data and lists the
  changes since the last refresh. `--alert-drop N` alerts at the user's threshold N. Never pick N yourself.
- Before relying on Google update dates, run `events sync` (read-only) and tell the user about differences. Write
  them with `--write` only when the user agrees. Record site changes the user mentions with `event add`.
- On BigQuery, run `ask <playbook> ... --estimate` first and tell the user the size before running it.
- The user can run everything without you: point them to `RUNBOOK.md`.

### Rules that stop wrong conclusions

- A Google update inside the window is **timing, not cause**. Say a cause only after `update_impact` shows which pages
  and queries moved inside the rollout window. Say where the update dates came from.
- **Seasonality needs three comparable years.** With fewer, say it cannot be settled.
- **Outlier days** are excluded only when the user names the cause. Show the figures with and without them (the
  `traffic_change` playbook does this).
- **Impressions versus click rate:** say which part of a click change comes from each (the playbooks split it).
- **Reach:** before saying visibility is unchanged, check `reach`. Flat impressions can hide a shrinking footprint.
- **Known breaks:** impressions and average position before mid-September 2025 are not comparable with later dates.
  The break is reported by industry, not confirmed by Google: say so when you cite it.
- If new data contradicts something you said earlier, say what changed and correct it.

## Step 6: hand back

Tell the user:

- where the database is (`GSC-setup/gsc.db`) and the date range it holds
- which reports you ran and where their output is
- the command to refresh the data next time

The list of reports and what each one answers is in the README, under "The reports".
