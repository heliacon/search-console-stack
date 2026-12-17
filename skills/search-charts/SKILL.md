---
name: search-charts
description: Chart rules for search performance data (Search Console, rankings, traffic) - which chart answers which question (waterfall for what drove a change, trend with update bands, indexed year-over-year overlay, reach), a validated colour palette for light and dark, labels, tables and the mistakes to avoid. Use when charting clicks, impressions, CTR, position or a change in them, in any tool.
---

# Charts for search data

If a general data-visualisation skill is available, follow it for method and colour validation; this skill adds the
search-specific choices.

## Which chart answers which question
| Question | Chart | Notes |
|---|---|---|
| What drove the change? | **Waterfall**: previous total -> each segment's change (largest loss first) -> current total, per day | totals in neutral grey, rises and falls in the diverging pair, signed labels on every step |
| How did it move over time? | **Line of clicks per day by week**, Google update windows and site events as shaded bands | per day, so short weeks at the ends and missing days do not look like dips |
| Is it seasonal? | **Indexed overlay**: the same window in each year, each indexed to its first full week = 100 | one line per year; needs three years to say anything |
| Showing for fewer pages? | **Bars of distinct pages / queries by segment**, previous vs current | state that distinct counts do not add up across segments |
| One number matters | **Stat tile** (headline per day and % change) | no chart needed |

## Rules specific to search data
- **Never two y-axes.** Clicks and position on one chart mislead; use two charts or index them.
- **Position axis:** lower is better. If position is charted, invert the axis or say "lower is higher on the page".
- **Per day, not totals**, whenever periods differ in length or have missing days.
- **Mark the known breaks** (for example October 2025 for position) on any trend that crosses them.
- **Update bands are timing.** Label them with the type and dates and the source; do not annotate them as causes.
- **Label the comparison** on every chart: dates, previous period or same weekdays last year, search type, table.
- **A table behind every chart.** The numbers must be readable without the chart and without colour.

## Palette (validated light and dark, all checks pass)
- Diverging (rise / fall): blue `#2a78d6` / red `#e34948` on light `#fcfcfb`; `#3987e5` / `#e66767` on dark `#1a1a19`.
- Single series: blue. Totals and neutral: grey `#898781`. Grid `#e1e0d9` (dark `#2c2c2a`).
- Text in ink colours (`#0b0b0b` / `#52514e`; dark `#f0efec` / `#c3c2b7`), never in the series colour.
- Colour is never the only signal: signed labels (+/-), a legend, and the table.

## Before shipping
Render it and look at it: label collisions, very wide bars when there are few categories (cap the width), a zero step
in a waterfall drawn as a visible baseline, dark mode legible.
