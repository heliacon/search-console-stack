---
name: seo-diagnosis
description: How to interpret a change in organic search traffic without guessing - separating demand, ranking, click rate, footprint, outlier days, Google update timing, seasonality, cannibalisation and tracking or data breaks, with the evidence each explanation needs before it can be stated. Use when explaining why search clicks or impressions moved, judging whether a Google update caused a change, or reviewing someone else's SEO conclusion.
---

# Diagnosing a search traffic change

A change in clicks always has a mechanical decomposition before it has a story. Decompose first, explain second, and
state only explanations the evidence reaches. Every candidate below names the evidence it needs.

## 1. Is the change real?
- **Data or tracking break**: a pull that failed, an export revision, a property or URL migration, a status-code
  change. Evidence: the two tables disagree on clicks (>1%), a known period's totals changed on re-run, a step on one
  exact date across every segment. Rule it out first.
- **Outlier days**: one or two days with a spike or a gap (a viral page, a news hit, an outage). Evidence: robust
  outlier test on daily clicks. Show the change with and without them; exclude them only when the cause is named.
- **Seasonality**: the same weeks move the same way in earlier years. Evidence: the same window in **three** years,
  each indexed to its own base. With two years or fewer, say seasonality cannot be settled.

## 2. Decompose the clicks
Clicks = impressions x click rate. Split every click change into the part from impressions and the part from click
rate, overall and by segment.
- **Mostly impressions** -> fewer searches or less visibility: go to demand, ranking and footprint.
- **Mostly click rate** -> the result shows but is chosen less: go to SERP features, snippets, position within page one.

## 3. Candidate explanations and the evidence each needs
| Explanation | Evidence that supports it | Evidence against |
|---|---|---|
| **Demand fell** (fewer people searching) | impressions down while average position is flat on the same queries; same pattern in brand queries; similar moves in external demand data | position worse on the queries that lost impressions |
| **Ranking loss** | position worse on queries and pages that lost clicks; concentrated in specific segments | position flat; loss spread evenly |
| **Footprint shrinking** | fewer distinct pages and queries with impressions (reach), often in the long tail | reach flat |
| **Click rate down** | impressions flat or up, CTR down; positions on page one unchanged | position worse (that is a ranking loss) |
| **Brand vs non-brand** | brand flat and non-brand down points away from demand for the business and towards generic visibility | both moving together suggests demand or tracking |
| **Google update** | the change starts inside the rollout window; the pages and queries that moved inside it are the ones that account for the loss; they did not move before it | change started before the window; the same pages move outside it |
| **Cannibalisation** | several of your pages share a query and their positions move against each other over time | several pages on one query is often correct (a page and its section); co-occurrence alone is not evidence |
| **Spread vs concentrated** | top 100 pages explain most of the change -> concentrated (look at those pages) | top movers explain a small share -> spread (look at templates, sections, site-wide factors) |

## 4. Rules
- **Timing is not cause.** An update overlapping the change is a lead, not a finding, until the pages and queries that
  moved inside its window are shown. Say where update dates came from (news sites, or the Search Status Dashboard).
- **Rank the parts, do not invent thresholds.** Say which segment or class carries the largest share of the change,
  with its share, not that it is "significant".
- **Name the comparison.** Previous period or the same weekdays a year earlier; one search type; per day.
- **Say what was not checked.** If a candidate was not tested, list it under limits rather than ruling it out.
- **Correct openly.** When a later check contradicts an earlier statement, say so and fix it.

## 5. A good answer has this shape
1. Headline change per day, with the comparison, search type and dates.
2. The decomposition: impressions vs click rate; brand vs non-brand vs anonymised; by segment; reach.
3. Outliers (with and without), update timing (as timing), seasonality status.
4. The explanation(s) the evidence supports, each with the evidence; the ones it does not, with why.
5. Limits, next to the findings.
