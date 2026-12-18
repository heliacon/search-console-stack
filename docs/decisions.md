# Decisions

The architectural decisions behind v1.2, written on 17 December 2026 after the work. Each says what was decided,
why and what it costs.

| ID | Decision | Why | Cost |
|---|---|---|---|
| D1 | Playbooks hold the analysis: a fixed sequence of reports and fixed logic that write numbered findings and limits. Agents route questions and quote findings | The same question gets the same analysis whichever agent asks. Agents were the main source of wrong conclusions | New questions need a new playbook or report, not a prompt |
| D2 | The toolkit uses only the Python standard library | It runs anywhere Python 3.10 runs, with no install, for people, agents and local models | Charts are hand-written SVG; no plotting library |
| D3 | Each report is written once and translated for SQLite or BigQuery by `toolkit/dialect.py` | One source of truth for every metric on both engines | Only constructs both engines support, or a dialect helper |
| D4 | The day is the unit of every test. Weekdays are matched, CTR is resampled by day, segments are Holm-adjusted, the change point works on ranks | Search data breaks textbook assumptions: impressions are not independent and weekdays differ | Tests need at least 7 days a period. See the search-stats skill |
| D5 | BigQuery runs through the `bq` command line as the user, with a dry run, `cost_limit_gb` and `--maximum_bytes_billed` | The user's own sign-in and a hard cost stop; no service account needed to analyse | `bq` must be installed and signed in |
| D6 | Search appearance is read from each row's `is_*` columns, not from a list | Google adds and retires appearance types; a list would drift | Not yet run on a real export (ROADMAP Next) |
| D7 | The MCP server wraps the command line in read-only tools | One code path for agents, MCP clients and people; the same checks and refusals | A subprocess per call |
| D8 | `pack` writes a file and the user decides where it goes. `--redact-queries` labels query cells, keeps page URLs and leaves the SQL out | Agents must not upload data. Queries can be personal; page URLs are the site's own | A page URL that is exactly a query's text is labelled in free-text findings |
| D9 | The demo data is the test fixture (`toolkit/demo.py`) | The tutorial's numbers are the tests' numbers, so docs cannot drift | The demo config stores an absolute path: moving the folder needs `python3 -m toolkit.demo` again |
| D10 | Docs live in the repository, not a wiki | They change with the code; `tests/test_docs.py` checks the quoted output | None found |
| D11 | Known breaks are listed per comparison: ranged breaks by overlap, step changes when they fall between the windows compared | A step between two windows a year apart makes that comparison invalid | Breaks need correct dates in the config |
| D12 | The dashboard runs its own fixed set of reports and is served on 127.0.0.1 only, rebuilt when opened (at most hourly on BigQuery). It answers only requests addressed to 127.0.0.1 or localhost, and refreshes only through a same-origin POST, at most every 5 minutes on BigQuery | Every panel has data whatever a playbook would decide; a local page needs no hosting and sends nothing anywhere; the age limit stops an open tab running up a BigQuery bill; the Host and origin checks stop another website reading the data (DNS rebinding) or forcing billed rebuilds | A rebuild per view on SQLite; BigQuery numbers can be up to an hour old |

## Known debt

| Debt | Repayment |
|---|---|
| `appearance` has not run on a real BigQuery export | ROADMAP Next |
| Report sections titled by report ID; a last-year overview can read like the headline | ENH-436 |
| The demo config holds an absolute database path | D9 above |
