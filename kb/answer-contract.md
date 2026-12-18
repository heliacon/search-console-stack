# Answer contract

Every answer about this data contains the items below, whoever writes it and whatever the question. Check the draft
against the list before sending it. An answer that misses an item is not finished.

## The items

| # | Item | What it means | Example from the worked example |
|---|---|---|---|
| 1 | **Headline per day, with dates** | the change as a figure per day over the days with data, with the start and end date of both periods | clicks per day 15.0 to 10.5, 3-30 Nov |
| 2 | **The comparison** | previous period (the same number of days just before) or the same dates 364 days back. Never calendar dates a year back | against the four weeks before |
| 3 | **Search type** | one search type per figure, stated on it. Never mix types | web search |
| 4 | **Where it came from** | the report as the findings name it. The table when the figure depends on it: site and URL tables can differ, impressions most | `(overview)`, `(contribution)` |
| 5 | **Limits beside the headline** | the limits that change how the headline reads go next to it, not at the end: known breaks, outlier days, too few years for seasonality, checks not made | one spike day inflates the headline |
| 6 | **With and without outlier days** | when the findings give a figure both ways, give both. Exclude a day only when its cause is named | 30% without 20 Oct, 59% with it |
| 7 | **Timing, not cause, for updates** | an update inside the window is timing. Say a cause only when `update_impact` shows the pages and queries that moved inside the rollout window and not before it. Say where the dates came from | lines up with the November core update: timing only |
| 8 | **Numbers only from the findings** | keep numbers and units as written. Do not compute new percentages, shares or differences. If a number is missing, run the report that gives it. (The trap cases in `evals/traps.json` ask a model for arithmetic on purpose: they test the calculation, not an answer to a user.) | every figure appears in FINDINGS.md |
| 9 | **What was not checked** | the checks this data cannot make (page indexing, crawl stats, security issues, manual actions, demand in Google Trends) are listed as not in this data, never as clean | not in this data: ask the user |
| 10 | **Corrections in the open** | if new data contradicts something said earlier, say what changed and correct it | |

## Shape

1. The headline with items 1 to 6 in one or two sentences.
2. The decomposition in the findings' order: impressions against click rate, query class, segment, reach.
3. Timing of updates and site events, as timing. Seasonality status.
4. The explanations the evidence supports, each with its evidence. The ones it does not support, with why.
5. Remaining limits and the next report to run.

## Copy and check

```
Answer check:
- [ ] Headline per day, both periods' dates
- [ ] Comparison named
- [ ] Search type on every figure
- [ ] Source report (and table where it matters)
- [ ] Limits next to the headline
- [ ] With and without outlier days, when given
- [ ] Updates as timing, dates' source named
- [ ] No number that is not in the findings
- [ ] Checks not in this data listed as not checked
```

`worked-example-traffic-change.md` shows an answer that meets this contract and one that does not. The rules behind
each item are in AGENTS.md under "Read and report the results" and "Rules that stop wrong conclusions".
