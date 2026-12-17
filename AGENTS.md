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

For questions such as "what drove the drop", "brand or non-brand", "are we showing for fewer pages", copy
`toolkit/config.example.json` to `toolkit/config.json`, fill it in with the user, and run the named reports
(`python3 -m toolkit.run list`). Follow `skills/gsc-analysis/SKILL.md`. Do not write ad hoc SQL when a report fits.

## Step 6: hand back

Tell the user:

- where the database is (`GSC-setup/gsc.db`) and the date range it holds;
- which reports you ran and where their output is;
- the command to refresh the data next time.

The list of reports and what each one answers is in the README, under "The reports".
