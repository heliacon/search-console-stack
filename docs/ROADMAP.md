# Roadmap

## v1.2 scope statement

Written on 17 December 2026, after the work, from three sources set down before or while it was built:

1. **Pete's companion article** ("A bunch of SQL"): its "What's in there" and "What can you do with this?" lists.
2. **The gap list from a ChatGPT session** on v1.1: 10 numbered gaps and 2 more for a multi-brand setup.
3. **Pete's requests on 17 December 2026**: tests for diagnose, charts, guides, the search-stats skill, `pack`, a local
   MCP server, one independent review, a quick start, tutorial and wiki, an install prompt, a prompt library, desktop
   agents, local models, credentials, BigQuery through MCP, the CLI or connectors. Also the rename.

Each item has an acceptance criterion and the evidence that meets it. Tests are in `tests/`.

| ID | Item | Source | Acceptance criterion | Evidence |
|---|---|---|---|---|
| S1 | Is a change real, where and when | Article; Pete | `ask diagnose` tests each level, goes deeper only on a real change, weekday-matched, segments Holm-adjusted, dates the step | `test_diagnose_*` (3), `DiagnoseReviewFixes` (3), `WeekdayMix` (2), change point tests |
| S2 | Query and page drivers inside an update window, with a control | Gap 1 | Movers inside each window and whether they moved before it | `test_update_drivers_show_the_mover_did_not_move_before`, `test_update_impact_*` |
| S3 | Click-rate drivers and click rate at the same position | Gaps 2, 3 | The CTR change splits exactly into position mix, same-position click rate and anonymised | `test_ctr_*` (3) |
| S4 | Several brands in one table | Gap 4 | One report across configs | `test_portfolio_puts_two_sites_in_one_table` |
| S5 | Page lifecycle by segment | Gap 5 | New, lost, growing, shrinking pages per segment with their clicks | `test_page_lifecycle_finds_the_lost_page`, `test_a_page_with_no_impressions_in_either_period_is_not_new` |
| S6 | An event log you can write to | Gap 6 | `event add` writes a sorted timeline | `test_event_add_writes_a_sorted_timeline` |
| S7 | Alerts at the user's threshold | Gap 7 | Alert only at the user's threshold and a test; days without data are not zero | `test_refresh_alert_uses_your_threshold_and_exit_code`, `MonitorMissingDays` (3) |
| S8 | A cost estimate before a playbook | Gap 8 | `ask --estimate` gives the total size; free on SQLite | `test_estimate_on_the_local_copy_costs_nothing`; BigQuery dry run not run here |
| S9 | Checkable Google update dates | Gap 10 | `events sync` reads the Search Status Dashboard and writes only with `--write` | `test_events_sync_reports_differences_and_writes` |
| S10 | Known numbers per brand | Extra gap | `record` and `check` flag a changed period | `test_check_passes_then_catches_a_change` |
| S11 | A brand-pattern helper | Extra gap | Flags likely variants and misspellings for review | `test_brand_helper_flags_a_close_misspelling_only` |
| S12 | Device, country and search appearance | Gap list preamble | Change by device and country; appearance read from the export's `is_*` columns, refused locally | `test_device_*`, `test_countries_*`, `test_appearance_*` (3); appearance not run on a real export |
| S13 | Charts and tables, minimum commentary | Article; Pete | Every chart type renders from real runs, signed labels, no external requests | `test_render.py` (4); B4 sign-off |
| S14 | Results for an agent without data access | Pete | `pack` writes one file; `--redact-queries` removes query text and keeps page URLs whole | `test_pack.py` (3); independent PASS on BUG-1220 |
| S15 | A local MCP server | Pete; article | Read-only tools over the CLI, survives bad input, works in a real client | `test_mcp_server.py` (7); Claude Code client run |
| S16 | Works with local models | Article; Pete | `agent_check` measures any OpenAI-compatible model; results published | `test_agent_check.py` (4); `docs/ways-to-run.md` table |
| S17 | Install with an agent | Article; Pete | Install prompt at the top of the README; AGENTS.md checks the install on demo data | `README.md`; AGENTS.md step 2 |
| S18 | Quick start, tutorial, wiki, prompt library | Pete | Docs quote real output; every command runs | `test_docs.py` (2); docs review |
| S19 | Credentials, ways to run | Pete | OAuth, service account, bulk export, `gcloud`; local, CLI, BigQuery MCP, own MCP, local models | `docs/credentials.md`, `docs/ways-to-run.md`; docs review |
| S20 | Statistics for search data | Pete | Day is the unit, weekdays matched, CTR by day, Holm, rank change point | `test_stats.py`; `skills/search-stats` |
| S21 | The article's questions | Article | Each question in "What can you do with this?" has a report or playbook | `docs/questions.md`; `test_every_named_playbook_report_and_file_exists` |
| S23 | A dashboard of the latest numbers, out of the box | Pete | `dashboard --serve` on 127.0.0.1 from the local database or BigQuery, latest 28 days by default, rebuilt when opened (limited on BigQuery); works on the demo with no credentials; refuses other hosts and cross-site refreshes; the chart skill's worked example | `test_render.py` (Dashboard, DashboardServer, DashboardEdges); `test_mcp_server.py`; fresh-clone run; independent security re-check |
| S24 | Skills and knowledge base upgrade | Pete | Four core errors with checked examples, answer contract, triage method, sourced Search Console facts, trap cases | Independent review PASS (ENH-437, BUG-1235); `test_agent_check.py` |
| S22 | Name: Web Data Toolkit | Pete | Repository `heliacon/web-data-toolkit`; README, CITATION and docs use it | Repository renamed 17 Dec 2026 |

## Scope drift

| Change | Why |
|---|---|
| Added: `toolkit.agent_check` | Measures whether a local model can drive the toolkit, so the article's local-model claim has numbers |
| Added: `docs/questions.md` | The tester asked for the article check to live in the repo |
| Added: `docs/decisions.md` and accessibility fixes to `report.html` | Milestone gate |
| Added: the dashboard (S23) and the skills and knowledge base upgrade (S24) | Pete's requests on 17 and 18 December 2026, after the first gate run |
| Kept experimental: the Bing pull | Owner's decision on 17 December 2026: off the diagram, still in the repo |
| Dropped | Nothing from the three sources |

## Won't have in v1.2

- Commentary or chart choices written by an agent. The toolkit writes fixed findings, tables and charts.
- A hosted service or a copy of the data anywhere but the user's machine or their own BigQuery.
- Joins to conversions, revenue or crawler logs. The article says these need other data sources.
- History older than the API's 16 months or the export's start (gap 9): that needs an older export, not code.
- Hourly data.
- Bing beyond the experimental pull.

## Now, next, later

| When | What |
|---|---|
| Done after the first gate | Python 3.10 minimum with patched dependencies (BUG-1224). `diagnose` gives the change and the pages with and without outlier days. Persona friction fixed (BUG-1225, BUG-1229). Run folders never shared (BUG-1231). The dashboard (S23). Skills and knowledge base (S24). Findings titles give the comparison dates (BUG-1232). Gate fixes BUG-1233, 1234, 1235 |
| Now | v1.2: publish |
| v1.2.1 | The rest of the chart pack for `report.html` (ENH-436): sections titled by question, other periods named (last year, the comparison period), a daily line with a strip of every day in place of the box plot, before-and-after arrows for movers, `chart.csv` and `chart.vl.json` beside each chart, CTR in percentage points, a table for one or two rows |
| Next | Run `appearance` on a real BigQuery export: needs the owner's export. Bing on the live API: needs the owner's API key |
| Later | More sources: GA4 sessions, server logs. A frontier model through `agent_check` for comparison |
