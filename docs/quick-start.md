# Quick start

First try the toolkit on made-up data, which needs nothing but Python. Then connect your own Search Console
property.

## Part 1: try it on the demo data (2 minutes)

You need Python 3.10 or later: check with `python3 --version`. The `python3` that comes with macOS is 3.9. If yours
is older, run `./setup.sh` in the folder after cloning it, then `source .venv/bin/activate` (Windows: `.\setup.ps1`,
then `.\.venv\Scripts\Activate.ps1`). The toolkit itself uses only the Python standard library.

```
git clone https://github.com/heliacon/web-data-toolkit.git
cd web-data-toolkit
python3 -m toolkit.demo
```

This writes `demo/demo.db` and `demo/config.json`. The demo history is made up: two years of one small site with a
spike on 20 October 2026 and a real drop from 10 November 2026. `docs/tutorial.md` walks through it.

Ask the first question:

```
python3 -m toolkit.run ask traffic_change \
  --start 2026-11-03 --end 2026-11-30 \
  --config demo/config.json
```

The answer is a numbered list of findings, each with the report it came from, then the limits. The first finding
is the headline:

```
1. Clicks per day 25.71 -> 10.5 (-59.2%); impressions per day 171.4 -> 150.0;
   CTR 0.15 -> 0.07; average position 4.0 -> 4.0 (lower is higher on the page).
```

Later findings find the spike and give the change without it (-30.0%). Every run is saved under `runs/` with its
SQL, its result and a manifest. To see the charts:

```
python3 -m toolkit.run render runs/<the folder after saved:>
```

Open the `report.html` it writes in a browser. The [tutorial](tutorial.md) renders a `diagnose` run, which has more
charts.

To see the latest numbers as a dashboard, run it as a local page:

```
python3 -m toolkit.run dashboard --serve --config demo/config.json
```

Open http://127.0.0.1:8765/. It shows the last 28 days of data against the 28 before, and reads the database again
each time you refresh it. Ctrl+C stops it. With your own data, leave out `--config`.

## Part 2: connect your own data

You need a Search Console property that you can read. Pick one path:

| Path | What it does | You need |
|---|---|---|
| API | Pulls up to about 16 months of history into a local database | Search Console read access |
| BigQuery to local | Copies the bulk export into the same local database each day | The bulk export set up, a service account |
| BigQuery only | Runs the reports on the export. Nothing is stored locally | The bulk export, the `bq` command line |

Many people do the API path first for the history, then BigQuery to local each day. For BigQuery only, skip steps
1 to 3: set `"engine": "bigquery"`, `project` and `dataset` in the config at step 4 and sign in with `gcloud init`
([credentials.md](credentials.md#5-bigquery-from-your-own-machine-with-the-toolkit)).

1. Install the pull scripts' packages:

   ```
   ./setup.sh        # Windows: .\setup.ps1
   ```

2. Get your credential file and put it in `GSC-setup/`: `client_secret.json` for OAuth or `service_account.json`
   for a service account. [credentials.md](credentials.md) has the steps from a Google account to the file. The
   `.gitignore` file excludes it. Never commit it.

3. Set the property and dates at the top of `GSC-setup/basic_gsc_pull.py`. For OAuth, also set
   `AUTH_METHOD = "oauth"` there. The default is `"service_account"`. Then pull. On Windows, activate with
   `.\.venv\Scripts\Activate.ps1`.

   ```
   source .venv/bin/activate
   cd GSC-setup
   python basic_gsc_pull.py
   python basic_check.py
   cd ..
   ```

4. Make your config. Copy the example and fill in the property, the host and your brand name:

   ```
   cp toolkit/config.example.json toolkit/config.json
   ```

   `toolkit/config.json` is the default config, so the commands below need no `--config`.

5. Check the numbers before you trust them:

   ```
   python3 -m toolkit.run run overview \
     --start 2026-11-01 --end 2026-11-28
   ```

   The note `cross-check: ... - ok` means the two Search Console tables agree.

6. Ask a question. `python3 -m toolkit.run playbooks` lists them with the questions each one answers.

## With a coding agent

### Run the agent on your own computer

Use a coding agent that runs on your desktop or laptop, in an app or in the terminal. For this toolkit, avoid cloud
and browser agents that run on someone else's machine:

- **Your data stays local.** The database, the credentials and every result stay on your computer. A cloud agent
  would need you to upload them.
- **The sign-in needs your browser.** The OAuth path opens a browser on the machine that runs the pull, for you to
  sign in to Google.
- **The demo and the reports run offline.** Only the pull scripts, BigQuery and `events sync` need the network.

### Pick an agent

| Agent | Runs as | Get it |
|---|---|---|
| Claude Code | Terminal and inside the Claude desktop app | [Claude Code](https://code.claude.com/docs/en/overview), [Claude desktop app](https://claude.com/download) |
| Codex | Terminal | [openai/codex](https://github.com/openai/codex) |
| Cursor | Desktop code editor with an agent | [Cursor](https://cursor.com/download) |

Any agent that can run commands and read files on your computer works, including one on a local model.
[Ways to run it](ways-to-run.md#5-a-local-model) shows how to check a local model first.

Open the agent in the folder you want the toolkit in. Then paste the install prompt at the top of the
[README](../README.md). [AGENTS.md](../AGENTS.md) gives the agent the steps and the rules. [prompts.md](prompts.md)
has prompts for the questions you will ask after that.

## Next

- [Tutorial](tutorial.md): diagnose a drop on the demo data, step by step.
- [RUNBOOK.md](../RUNBOOK.md): every command, for running it yourself without an agent.
- [kb/mistakes.md](../kb/mistakes.md): the mistakes that lead to wrong conclusions and the check for each.
