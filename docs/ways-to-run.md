# Ways to run it

The SQL is written once and the analysis logic is fixed in the toolkit, so the same question gets the same answer
whichever way you reach the data and whichever agent asks. This page compares the ways.

| Way | Where the data is | What runs | Agent needs |
|---|---|---|---|
| [Local database](#1-local-database) | `GSC-setup/gsc.db` on your machine | Everything | To run commands, or nothing: you can run it yourself |
| [BigQuery with the Google Cloud CLI](#2-bigquery-with-the-google-cloud-cli) | The bulk export in BigQuery | Everything, with a cost check first | To run commands, with `bq` signed in |
| [BigQuery through an MCP server or connector](#3-bigquery-through-an-mcp-server-or-connector) | The bulk export in BigQuery | The SQL only | A BigQuery connector |
| [The toolkit's own MCP server](#4-the-toolkits-own-mcp-server) | Local database or BigQuery, as the config says | Everything that reads: playbooks, reports, SQL, check, render, dashboard, pack | An MCP client, such as a desktop app |
| [A local model](#5-a-local-model) | Any of the above | Any of the above | A model you have checked with `agent_check` |

## 1. Local database

The default. The pull scripts copy your data into SQLite and every report, playbook and chart runs offline. The
toolkit uses only the Python standard library. Nothing leaves your machine.

```
python3 -m toolkit.run ask traffic_change --start 2026-11-01 --end 2026-11-28
```

The [quick start](quick-start.md) sets it up and [credentials.md](credentials.md) covers the access.

## 2. BigQuery with the Google Cloud CLI

Set `"engine": "bigquery"`, `project` and `dataset` in `toolkit/config.json`. The toolkit runs each query through
the `bq` command line as you: a dry run first, a stop above `cost_limit_gb` and `--maximum_bytes_billed` as a second
guard. All the playbooks work. The `appearance` report, for rich results, works only here, because the local copy
does not keep the search-appearance columns.

```
gcloud init
python3 -m toolkit.run ask diagnose --start 2026-11-10 --end 2026-11-30 --estimate
python3 -m toolkit.run ask diagnose --start 2026-11-10 --end 2026-11-30
```

[Credentials section 5](credentials.md#5-bigquery-from-your-own-machine-with-the-toolkit) has the install and the
roles.

## 3. BigQuery through an MCP server or connector

For an agent that reaches BigQuery only through a connector, such as a chat app with no command line. Two options
from Google:

| Server | How it connects | Read-only | Source |
|---|---|---|---|
| BigQuery remote MCP server | Add `https://bigquery.googleapis.com/mcp` as a remote MCP server in your client. OAuth with your Google account | Use its `execute_sql_readonly` tool. Its `execute_sql` tool is the only one that can write | [Use the BigQuery MCP server](https://cloud.google.com/bigquery/docs/use-bigquery-mcp) |
| MCP Toolbox for Databases | Runs on your machine with its BigQuery prebuilt tools. Needs `BIGQUERY_PROJECT` | Set `BIGQUERY_READONLY=true` | [googleapis/mcp-toolbox](https://github.com/googleapis/mcp-toolbox) |

The remote server needs the roles `roles/mcp.toolUser`, BigQuery Job User and BigQuery Data Viewer.

**What works this way.** A connector runs SQL. The playbooks, the statistical tests, the per-day maths and the
findings run in the toolkit's Python, so they do not run through a connector. The agent can still use the toolkit's
SQL:

```
python3 -m toolkit.run sql contribution --engine bigquery --start 2026-11-03 --end 2026-11-30
```

This prints two queries. The first gives the sums for each period. The second gives the days with data in each
period. Divide the sums by those days for per-day figures, because a period with missing days otherwise looks like
a fall. The standard reports in `queries/` also run through a connector after you fill in their placeholders.

Where the agent can run commands, use way 2. It is the same data with the whole analysis.

**Or bring the results to the chat app.** Run the analysis on your machine, then
`python3 -m toolkit.run pack runs/<folder>`. It writes `PACK.md`: the findings, the limits, each report's rows and
SQL, the reporting rules and the glossary, in one file to upload. It holds results only, never the database. Add
`--redact-queries` to write `PACK-redacted.md` instead: query text replaced by labels such as query-001 and the SQL
left out.

## 4. The toolkit's own MCP server

For an MCP client that cannot run commands, such as a desktop chat app. The server runs on your machine, uses only
the Python standard library and gives the client the whole analysis as tools: `list_playbooks`, `list_reports`,
`ask`, `run_report`, `get_sql`, `check`, `render`, `dashboard` and `pack`. Every tool runs the same command line an agent would,
so the checks and refusals are the same. No tool records periods, edits the config or sends data anywhere.

Claude Code:

```
claude mcp add web-data-toolkit -- \
  python3 /path/to/web-data-toolkit/toolkit/mcp_server.py \
  --config /path/to/web-data-toolkit/toolkit/config.json
```

A desktop app that reads an `mcpServers` file:

```
{"mcpServers": {"web-data-toolkit": {"command": "python3",
  "args": ["/path/to/web-data-toolkit/toolkit/mcp_server.py",
           "--config", "/path/to/web-data-toolkit/toolkit/config.json"]}}}
```

The server tells the client the reporting rules when it connects: quote the findings as written, put the limits next
to the headline and treat an update as timing, not cause.

## 5. A local model

A local model can drive the toolkit, because the toolkit does the analysis. The model only has to pick the command
and report the findings without changing them. How well it does that depends on the model. Check yours on the demo
data before you trust it with your own:

```
python3 -m toolkit.agent_check --base-url http://127.0.0.1:11434/v1 --model <name>
```

Any OpenAI-compatible server works: Ollama, LM Studio, llama.cpp, vLLM or a LiteLLM gateway. The check scores
three things:

- **Routing:** 6 questions. The model gets AGENTS.md as its only instructions. Its commands are run on the demo data
  and an error is fed back once, as an agent would see it. A pass is the right playbook or report with the dates
  asked for.
- **Reporting:** 6 checks on its answer from the `traffic_change` findings: the headline numbers, the figure
  without the outlier day, the outlier day itself, the click-rate split, no Google update named as the cause and no
  number that is not in the findings.
- **Traps:** 8 questions with one number as the answer, from `evals/traps.json`. The model gets AGENTS.md and
  `kb/mistakes.md`. It can run toolkit commands for up to 3 rounds and see their output, then gives the number. A
  pass is a number within the case's tolerance of the right answer. The output names the trap when the number
  matches a wrong method.

The traps run on a separate copy of the demo data with extra rows in October and November 2026: a query that shows
two pages, anonymised mobile queries and image search. With these rows each wrong method gives its own number:

| Case | Question, 3-30 November 2026 unless stated | Right | Tolerance | The trap gives |
|---|---|---|---|---|
| site_position | site average position, web | 10.0 | 0.1 | 7.8 mean of row positions, 9.0 without the +1, 10.63 URL table, 9.57 mean of devices |
| page_position | average position of /a, web | 8.125 | 0.05 | 9.5 mean of row positions, 7.125 without the +1, 10.0 the site's position |
| page_share | share of web impressions on /a | 28.07% | 0.3 | 31.37% page impressions over site impressions |
| site_impressions | site impressions, web | 14,280 | 70 | 15,960 URL table, 5,600 without anonymised queries, 25,480 web and image added |
| site_ctr | site click rate, web | 3.235% | 0.1 | 2.895% URL table, 5.25% without anonymised queries, 2.033% web and image, 8.52% mean of query classes |
| combined_ctr | click rate of brand and non-brand together, web | 5.25% | 0.1 | 11.81% mean of the two click rates |
| october_november | change in web clicks, October to November | -45.24% | 0.3 | -47.0% month totals over 31 and 30 days |
| image_ctr | site click rate, image search | 0.5% | 0.05 | 2.033% web and image added, 3.235% web only |

The right answers come from the toolkit's own reports on that data. The tests compute them again from the reports
and each trap answer from the wrong method in SQL. No real model has been run on the traps yet.

Routing and reporting results on 17 December 2026, 4-bit MLX builds on an Apple Silicon Mac, temperature 0:

| Model | Runs | Routing | Reporting | What went wrong |
|---|---|---|---|---|
| Qwen3-Coder-30B-A3B-Instruct | 2 | 5/6 and 3/6 | 3/6 and 5/6 | Wrong dates. Once named the update as a cause. Computed an impressions percentage of its own |
| Mistral-Small-3.2-24B-Instruct-2506 | 1 | 6/6 | 4/6 | Computed percentages of its own and left out the figure without the outlier day |

The two runs of the same model differ, even at temperature 0. Treat one run as a sample.

A local model can run this. Reporting is its weak part: both models above computed numbers that are not in the
findings. One of those numbers was wrong. With a local model:

- Read `FINDINGS.md` yourself, or check every number in the model's answer against it.
- Prefer the model that routes best. A wrong command fails loudly. A wrong number in a fluent answer does not.
- Run `agent_check` again when you change the model or AGENTS.md.

The toolkit helps by failing loudly: `ask` with a report name or `run` with a playbook name stops with the command
to use instead. The check feeds that message back to the model.
