---
name: seo-diagnosis
description: Interprets a change in Google organic search traffic without guessing and reviews SEO conclusions. Gives a triage checklist built from Google's guide to debugging traffic drops, what each shape of the line can mean and the evidence each explanation needs before it can be stated - demand, ranking, click rate, footprint, outlier days, Google update timing, seasonality, migrations, mix effects, cannibalisation and data breaks. Use when the user asks why organic traffic, clicks or impressions dropped or rose, why rankings or CTR fell, whether the core update hit us, what a GSC (Google Search Console) chart means, or asks to check or review someone else's SEO explanation. For running the reports themselves, use gsc-analysis.
---

# Diagnosing a search traffic change

A change in clicks always has a mechanical decomposition before it has a story. Decompose first, explain second. State
only explanations the evidence reaches. Every candidate below names the evidence it needs.

Commands are `python3 -m toolkit.run ...` from the Web Data Toolkit repository. The full question-to-command map is
`docs/questions.md`. Every answer follows `kb/answer-contract.md`.

## Triage checklist

The order is the toolkit's own. The checks come from Google's guide to debugging search traffic drops and its 2021 post
on analysing them (sources at the end). The guide groups its checks by cause and gives no sequence. Copy the checklist into your working notes and tick each step. Do not skip a step because an earlier one gave a
plausible story.

```
Triage progress:
- [ ] 1. Anomalies: Google's data anomalies page and the known breaks for these dates
- [ ] 2. Shape of the line: a cliff, a slow decline, a step, a spike, a yearly repeat
- [ ] 3. 16 months: does the same window move the same way a year earlier?
- [ ] 4. Same days of the week: per day, previous period or 364 days back
- [ ] 5. Breakdowns: query class, page segment, pages, queries, country, device, appearance
- [ ] 6. Each search type on its own: WEB, IMAGE, VIDEO, NEWS, DISCOVER, GOOGLE_NEWS
- [ ] 7. Not in this data: ask the user
      - [ ] Page indexing report (site-wide drops)
      - [ ] Crawl stats report (server errors, robots.txt fetch failures)
      - [ ] Security issues report
      - [ ] Manual actions report
      - [ ] Google Trends for the top queries (demand)
```

**1. Anomalies.** Read the known breaks in the `search-console-data` skill and the config's `known_breaks`. Run `check`
when a known period exists. A cross-check that is not `ok` in `run overview` stops the analysis until it is explained.

**2. Shape of the line.** `run weekly` (update and site event labels) or `ask diagnose` (tests the change and finds when
it started). Name the shape, then use the shape table below. A shape is a lead, not a finding.

**3. 16 months.** `run yoy_monthly` or `ask yoy_health` over the longest range the data holds. Google suggests 16 months
to see whether a drop repeats each year. One earlier year is a lead only: seasonality needs three comparable years
(`run seasonality`).

**4. Same days of the week.** Compare per day, against the previous period or `--compare yoy` (the same dates 364 days
back). Never calendar dates a year back.

**5. Breakdowns.** `ask traffic_change` covers query class, segments, the impressions and click-rate split, reach and
outlier days. Then `run segment_drill --segment <name>`, `run page_lifecycle`, `run countries`, `run devices` and, on
BigQuery, `run appearance` (rows overlap, never add them up).

**6. Each search type.** `queries/site/site_search_type_breakdown.sql` shows all types side by side. Run a playbook again
with `--search-type` for any type that moved. Never mix types in one figure.

**7. Not in this data.** These reports live in Search Console or other tools. The toolkit cannot see them. Write
"not in this data: ask the user" for each one that could explain the shape. List it under limits until the user
answers. Do not call a site clean because these were not checked.

## Shape of the line and what it can mean

| Shape | Can mean | Evidence it needs | Not in this data: ask the user |
|---|---|---|---|
| **Cliff on one date, every segment** | data or tracking break; site-wide technical issue (Google: a site-wide issue such as the site being down gives a sharp drop); property or host change | the step on the same date in every segment (`run daily_segments`, `ask diagnose`); cross-check; `check`; a known break or site event on that date | crawl stats, page indexing, server logs |
| **Cliff or step on one segment only** | a release, template, redirect or `noindex` change on those pages; an update that hit that page type | the step confined to the segment (`ask diagnose` level 3, `run segment_drill`); lost pages in `run page_lifecycle`; a site event on the date (`impact`) | the release log, URL Inspection on a few pages |
| **Slow decline over weeks** | a page-level issue picked up as Google recrawls (Google says these decline more slowly); ranking erosion; falling demand; a shrinking footprint | position worse on the queries that lost (`queries/site/site_query_movers.sql`); falling reach (`run reach`); lost pages (`run page_lifecycle`); brand and non-brand both falling points to demand | page indexing, Google Trends |
| **Yearly repeat** | seasonality | the same window in three years, each indexed (`run seasonality`, `ask yoy_health`); 16 months shows one repeat at most | Google Trends for the top queries |
| **Step inside an update window** | the update, as timing | the pages and queries that moved inside the window and not before it (`ask update_impact`, `run update_drivers`); dates checked with `events sync` | none: the toolkit has the dates |
| **One or two days off the line** | outlier days (news, a viral page, an outage, a logging gap) | `run outlier_days`, then `run outlier_drivers --day YYYY-MM-DD`; the change with and without them | what happened that day |
| **Clicks down, impressions flat** | presentation (Google: titles and snippets, competitors' rich results), a device shift, a lost rich result | `run ctr_drivers` shows the change at the same position; `run devices`; `run appearance` (BigQuery) | how the results page looks now |
| **Page losses with a flat site total** | a migration or canonical reassignment: clicks moved from old URLs to new ones | lost pages in `run page_lifecycle` matched by new pages; the site total flat in `run overview`; the same queries landing on the new URLs (`queries/url/url_page_query_pairs.sql` for both periods); a migration in `site_events` | the redirect map, the Google-selected canonical in URL Inspection |
| **Site CTR or position improves while queries worsen** | a mix effect: low-ranked or low-CTR impressions dropped out, so the site average rises while most queries fall | `run ctr_drivers` (the position mix part against the same-position part); falling reach (`run reach`); query-level movers (`queries/site/site_query_movers.sql`); the industry-reported impressions and position break of mid-September 2025 | none |

A mix effect also runs the other way: every query can hold steady while site CTR falls, because impressions moved to
queries with lower click rates. Never read a site average as a per-query trend.

## 1. Is the change real?
- **Data or tracking break**: a pull that failed, an export revision, a property or URL migration, a status-code
  change. Evidence: the two tables disagree on clicks (>1%), a known period's totals changed on re-run, a step on one
  exact date across every segment. Rule it out first.
- **Outlier days**: one or two days with a spike or a gap (a viral page, a news hit, an outage). Evidence: robust
  outlier test on daily clicks. Show the change with and without them. Exclude them only when the cause is named.
- **Seasonality**: the same weeks move the same way in earlier years. Evidence: the same window in **three** years,
  each indexed to its own base. With two years or fewer, say seasonality cannot be settled.

## 2. Decompose the clicks
Clicks = impressions x click rate. Split every click change into the part from impressions and the part from click
rate, overall and by segment.
- **Mostly impressions** -> fewer searches or less visibility: go to demand, ranking and footprint.
- **Mostly click rate** -> split it again: a **position mix** effect (impressions moving to lower positions, at the
  old click rates) is a ranking loss. A change in **click rate at the same position** is a presentation loss (titles,
  snippets, SERP features, intent). Never call a click-rate fall a ranking loss without this split.

## 3. Candidate explanations and the evidence each needs
| Explanation | Evidence that supports it | Evidence against |
|---|---|---|
| **Demand fell** (fewer people searching) | impressions down while average position is flat on the same queries; same pattern in brand queries; similar moves in external demand data | position worse on the queries that lost impressions |
| **Ranking loss** | position worse on queries and pages that lost clicks; concentrated in specific segments | position flat; loss spread evenly |
| **Footprint shrinking** | fewer distinct pages and queries with impressions (reach), often in the long tail | reach flat |
| **Click rate down** | impressions flat or up, CTR down; positions on page one unchanged | position worse (that is a ranking loss) |
| **Brand vs non-brand** | brand flat and non-brand down points away from demand for the business and towards generic visibility | both moving together suggests demand or tracking |
| **Google update** | the change starts inside the rollout window; the pages and queries that moved inside it are the ones that account for the loss; in a control period before the window they did not move | change started before the window; the same pages move in the control too |
| **Migration or canonical reassignment** | lost URLs matched by new URLs on the same queries; site total flat; a recorded migration | the lost URLs' queries gone from every URL |
| **Mix effect** | site CTR or position moves one way while most queries move the other; reach or the query set changed | per-query figures move with the site average |
| **Cannibalisation** | several of your pages share a query and their positions move against each other over time | several pages on one query is often correct (a page and its section); co-occurrence alone is not evidence |
| **Spread vs concentrated** | top 100 pages explain most of the change -> concentrated (look at those pages) | top movers explain a small share -> spread (look at templates, sections, site-wide factors) |

## 4. Rules
- **Timing is not cause.** An update overlapping the change is a lead, not a finding, until the pages and queries that
  moved inside its window are shown. Say where update dates came from (news sites or the Search Status Dashboard).
- **Rank the parts, do not invent thresholds.** Say which segment or class carries the largest share of the change,
  with its share, not that it is "significant".
- **Name the comparison.** Previous period or the same weekdays a year earlier, one search type, per day.
- **Say what was not checked.** If a candidate was not tested, list it under limits rather than ruling it out. The
  checks in step 7 of the triage are never tested by this data.
- **Correct openly.** When a later check contradicts an earlier statement, say so and fix it.

## 5. Reviewing someone else's conclusion
Run the triage checklist against their claim. For each claim, name the shape it assumes, the evidence it needs from
the tables above and whether that evidence was shown. Then check the answer against `kb/answer-contract.md`.
`kb/worked-example-traffic-change.md` has a bad answer taken apart this way.

## 6. A good answer
Follow `kb/answer-contract.md`. In short: the headline per day with dates, the comparison and search type, the table it
came from, the limits beside it, figures with and without outlier days when given, update timing as timing, every number
from the findings.

## Sources
- Google Search Central, "Debugging drops in Google Search traffic":
  https://developers.google.com/search/docs/monitor-debug/debugging-search-traffic-drops
- Google Search Central Blog, "Analyzing Google Search traffic drops" (20 July 2021):
  https://developers.google.com/search/blog/2021/07/search-traffic-drops
