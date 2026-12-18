# Questions and the report that answers each

This page is the one map from a question to the command that answers it. AGENTS.md keeps a short copy of the first
rows for agents that read only that file. The skills link here.

Each question below has a playbook (`python3 -m toolkit.run ask ...`), a named report (`python3 -m toolkit.run run ...`)
or a standard SQL report in `queries/`. Add `--start` and `--end` to the commands. Prefer a playbook, then a named
report, then a standard SQL report through `sqlfile`. Write custom SQL only when nothing here fits: say so and save it
in the `custom` folder under `queries/` with a header. Before interpreting the results, read the triage checklist in
`skills/seo-diagnosis/SKILL.md`. Every answer follows `kb/answer-contract.md`.

## Route a question

| The user asks | Run |
|---|---|
| Is this change real? When did it start? Where exactly did we lose? | `ask diagnose` (tests each level; goes deeper only where the change is real) |
| Why did clicks drop or rise? What drove the change? What happened last month? Impressions dropped, clicks fell | `ask traffic_change` (add `--compare yoy` for against last year) |
| Did a Google update hit us? What changed during the update? | `ask update_impact` (a range that includes the update and a few weeks before it) |
| How are we doing against last year? Is it seasonal? | `ask yoy_health` |
| Are we showing for fewer pages or searches? Is our footprint shrinking? | `ask visibility` |
| What happened on one day? | `run outlier_drivers --day YYYY-MM-DD` (the range is the days to compare it with); to find odd days first, `run outlier_days` |
| Why did click rate fall: ranking or presentation? | `run ctr_drivers` |
| Did click rate fall because of a device shift or a rich-result change? | `run devices`; `run appearance` (BigQuery only; rows overlap, never add them up) |
| Which countries drove the change? | `run countries` |
| Which pages are new, lost, shrinking, by page type? | `run page_lifecycle` |
| Where inside one segment is the change? | `run segment_drill --segment <name>` |
| Which pages and queries moved inside an update window, with a control? | `run update_drivers` (also inside `update_impact`) |
| Which search type moved? | `queries/site/site_search_type_breakdown.sql`, then the playbook again with `--search-type` |
| Is the brand pattern right? | `run brand_helper`; show the user the flagged queries, never change the pattern yourself |
| Which URL patterns should the segments use? | `run segment_helper`; propose patterns, change the config only when the user agrees |
| Compare several sites | `portfolio <report> --configs <folder or a,b>` |
| Did a release, test or update change anything? | `impact` (each event in the timeline: after against before, tested) |
| Are the latest days unusual for this time of year? | `alerts --end <latest day> --alert-drop N` (N is the user's threshold; never pick it yourself) |
| Are the Google update dates right? | `events sync` (read-only); `--write` only with the user's agreement |
| How are we doing right now? The latest numbers at a glance | `dashboard --serve` (a local page; the latest 28 days against the 28 before) |
| A single view of the data | `run overview`, `run contribution`, `run query_classes`, `run reach`, `run weekly`, `run yoy_monthly`, `run seasonality`, `run update_windows` |
| A standard SQL report | `sqlfile <file in queries> [--set OLD=NEW]` (property and BigQuery dates filled in) |

When a question matches several rows, run `diagnose` or `traffic_change` first, then `update_impact` if a Google update
is part of the question.

## Questions from the companion article

### Performance monitoring

| Question | Answer with |
|---|---|
| What changed in my search performance over the last month? | `ask traffic_change` |
| Which sections of my site are contributing most to growth or to decline? | `run contribution`; `ask diagnose` level 3 tests each section |
| Am I becoming more or less dependent on brand searches? | `run query_classes` (brand, non-brand, anonymised) |
| Am I appearing for more or fewer unique queries and pages? | `run reach`; `ask visibility` |

### Diagnostics

| Question | Answer with |
|---|---|
| Is a decline in clicks primarily due to a change in impressions or click rate? | `ask traffic_change` splits the change; `ask diagnose` levels 1 and 2 test it |
| Is the decline concentrated in a handful of pages or spread across the site? | `run segment_drill --segment <name>`: the share the top pages hold |
| Did a change in performance coincide with an update? | `ask update_impact`; `run update_drivers` adds a control period |
| Are unusual days distorting my comparisons? | `run outlier_days`; `ask traffic_change` gives the change with and without them |
| Are there issues with the completeness or consistency of my data? | The cross-check in `run overview`; `record` and `check`; `GSC-setup/basic_check.py` |

### Finding opportunities

| Question | Answer with |
|---|---|
| Which pages or queries have high impressions but a low click rate? | `queries/site/site_ctr_opportunities.sql` |
| Which queries are just outside the first page of results? | `queries/site/site_striking_distance.sql`, `queries/url/url_striking_distance.sql` |
| Which previously successful pages have stopped bringing traffic? | `run page_lifecycle` (lost pages); `queries/url/url_page_movers.sql` |
| Which parts of my site are growing in search visibility? | `run reach` by segment; `run contribution` |

### Long-term analysis

| Question | Answer with |
|---|---|
| How has my search footprint changed over the last five years? | `queries/url/trends/url_footprint_trend.sql` |
| Is this growth seasonal? | `ask yoy_health`: three complete years are needed to say |
| What happened after a site migration or redesign? | `event add` the change, then `impact` |
| How does search performance relate to conversions, revenue or crawler activity? | Not covered: it needs other data sources joined to this one |

Run `python3 -m toolkit.run playbooks` for the questions each playbook answers and `python3 -m toolkit.run list` for
every report.
