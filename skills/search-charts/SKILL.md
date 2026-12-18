---
name: search-charts
description: Chart rules for Google Search Console (GSC), organic traffic and rankings data - which chart answers which question (waterfall for what drove a change, trend with Google update bands, indexed year-over-year overlay, reach), a validated colour palette for light and dark, labels, tables and the mistakes to avoid. Use when charting or plotting clicks, impressions, CTR, position or a change in them in any tool - for example a chart of why clicks fell, organic traffic over time, rankings before and after an update or a year-over-year comparison.
---

# Charts for search data

If a general data-visualisation skill is available, follow it for method and colour validation. This skill adds the
search-specific choices.

## Which chart answers which question
| Question | Chart | Notes |
|---|---|---|
| What drove the change? | **Waterfall**: previous total -> each segment's change (largest loss first) -> current total, per day | totals in neutral grey, rises and falls in the diverging pair, signed labels on every step |
| How did it move over time? | **Line of clicks per day by week**, Google update windows and site events as shaded bands | per day, so short weeks at the ends and missing days do not look like dips |
| Is it seasonal? | **Indexed overlay**: the same window in each year, each indexed to its first full week = 100 | one line per year; needs three years to say anything |
| Showing for fewer pages? | **Bars of distinct pages / queries by segment**, previous vs current | state that distinct counts do not add up across segments |
| One number matters | **Stat tile** (headline per day and % change) | no chart needed; the arrow and sign carry the change, not colour; position says "lower is higher on the page" |
| Which device, country, appearance or page group moved? | **Diverging bars** from zero, largest change first, signed labels | not a waterfall when rows overlap (search appearance): their changes do not add up |
| Ranking or presentation? | **Diverging bars** of the `ctr_drivers` parts (position mix, same position, anonymised) | the parts add up to the CTR change |
| Is the change bigger than day-to-day spread? | **Daily line, the comparison period day for day, then a strip of every day per period with its median** | 7-day average bold, each day faint; the axis from the 95th percentile, so a spike day sits at the edge with its value and never squashes the rest |
| Which pages and queries gained and lost most? | **Arrows from before to now** for the top 10 by size of change, then the table sorted by change | grey dot before, arrow head now; blue rose, red fell; page paths, not full URLs |
| Did a page move only inside the update window? | **Scatter**: change before the window (x) against change inside it (y), one panel per window | a page on the vertical line moved only inside the window; timing, still not cause |
| When did each segment change? | **Small multiples of single-series areas**, each on its own scale | say "own scale: compare shapes, not heights"; never a stacked area of many segments |

## A dashboard: the worked example
`toolkit/dashboard.py` applies every rule here on one page (`python3 -m toolkit.run dashboard --serve`). Copy its
choices when building a dashboard in another tool:

| Row | Panel | Encoding |
|---|---|---|
| 1 | **Stat tiles**: clicks per day, impressions per day, CTR, average position | big value; change as ▲/▼, signed absolute and % (position in places, no %); "beyond / within normal variation" from the weekday-matched test; sparkline of the 7-day average with the comparison dashed behind it. A tile chooses the main chart's metric |
| 2 | **Main chart** (two thirds) and **top queries** (one third) | 7-day average bold over faint daily values; the comparison period dashed, day for day; update windows shaded with a ▲ under the axis, no text in the plot; the axis set from the 95th percentile, so a spike day is a hollow marker at the edge with its value in the tooltip, not stretching the axis; position axis inverted, no fill under it; crosshair tooltip with both dates and values |
| 3 | **Small multiples** of the four metrics | the same encoding at a small size, each on its own scale |
| 4 | **What drove the change** (segments) and **ranking or presentation** (`ctr_drivers` parts) | diverging bars on a zero line, largest change first, with before, now and change columns |
| 5 | **Gained and lost**: pages and queries | top 5 gains and top 5 losses by change in clicks per day, position before → now; a floor on impressions per day so tiny rows do not fill the list |
| 6 | **Top pages**, countries, devices, brand and non-brand | tables, or diverging bars for the splits; a panel is left out when the data has fewer than two rows |

Colour only for direction (the diverging pair below); the change always has a sign and an arrow too. Light and dark
both, with a switch. Every number is in a table or tooltip.

## Titles and chart data
- Title each chart by the question it answers ("Which page segments drove the change?"), with the report name small beside it.
- A chart over another period than the main one says so first: "Last year, for comparison", "The comparison period".
- CTR changes in percentage points, not fractions. One or two rows: a table, not a chart.
- `render` writes `chart.csv` (tidy rows) and `chart.vl.json` (a Vega-Lite spec that reads it) beside each chart, to draw it again in another tool.

## Rules specific to search data
- **Never two y-axes.** Clicks and position on one chart mislead. Use two charts or index them.
- **Position axis:** lower is better. If position is charted, invert the axis or say "lower is higher on the page".
- **Per day, not totals**, whenever periods differ in length or have missing days.
- **Mark the known breaks** (for example impressions and position from mid-September 2025, an industry-reported break) on any trend that crosses them.
- **Update bands are timing.** Label them with the type, dates and source. Do not annotate them as causes.
- **Label the comparison** on every chart: dates, previous period or same weekdays last year, search type, table.
- **A table behind every chart.** The numbers must be readable without the chart and without colour.

## Palette (validated light and dark, all checks pass)
- Diverging (rise / fall): blue `#2a78d6` / red `#e34948` on light `#fcfcfb`. On dark `#1a1a19`: `#3987e5` / `#e66767`.
- Single series: blue. Totals and neutral: grey `#898781`. Grid `#e1e0d9` (dark `#2c2c2a`).
- Text in ink colours, never in the series colour: `#0b0b0b` / `#52514e` on light, `#f0efec` / `#c3c2b7` on dark.
- Colour is never the only signal: signed labels (+/-), a legend and the table.

## Before shipping
Render it and look at it: label collisions, very wide bars when there are few categories (cap the width), a zero step
in a waterfall drawn as a visible baseline, dark mode legible.
