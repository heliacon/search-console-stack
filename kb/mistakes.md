# Analysis mistakes and what to do instead

## Four core errors

Check every number against these four first. Demo numbers come from the made-up demo data:
`python3 -m toolkit.demo /tmp/kbf-demo`, then the command named in the last column, run on 18 Dec 2026. Never
report demo numbers as a user's. Google sources are in `skills/search-console-data/SKILL.md`.

| Mistake | What it looks like | Right method | Check with this toolkit | Demo number |
|---|---|---|---|---|
| **Site and page impressions mixed** | Page impressions added up to a site total, or site clicks divided by page impressions. By property, one result with 3 of your links is 1 impression. By page it is 3 | One table per calculation: site table for site totals, URL table for pages. Name the table on every figure | `python3 -m toolkit.run run overview --start D1 --end D2` prints one row per table and a cross-check note | The demo cannot show it. Both tables hold 114,600 impressions over 760 days, built equal. `sqlite3 /tmp/kbf-demo/demo.db` with `SUM(impressions)` on each table. The overview cross-check reads 0.0% |
| **Averages averaged** | `AVG(ctr)` or `AVG(position)` over rows or days. Small rows weigh as much as large ones | CTR = `SUM(clicks) / SUM(impressions)`. Position = `SUM(sum_*position) / SUM(impressions) + 1` | `python3 -m toolkit.run sql <report> --start D1 --end D2 \| grep -ic 'avg('` prints 0 | Nov 2026, WEB, site table: mean of row CTRs 8.56%, ratio of sums 7.20%. `sqlite3` with `AVG(clicks*1.0/impressions)` and `SUM(clicks)*1.0/SUM(impressions)`. The overview report gives `ctr_now` 0.072 |
| **Totals compared over unequal days** | A 31-day month against a 30-day month on totals, or a period with missing days | Divide each total by the days that have data. Compare per day | `python3 -m toolkit.run run overview --start D1 --end D2` reports per-day columns. `sql overview` prints the days-with-data query | Aug 2026: 465 clicks over 31 days. Sep 2026: 450 over 30. Totals fall 3.2%. Per day both are 15.0. `sqlite3` grouped by month on the site table |
| **Average position calculated wrongly** | No `+ 1` on the zero-based sum, an unweighted mean, or a position for Discover or Google News | Impression-weighted topmost position: `SUM(sum_position) / SUM(impressions) + 1`, `sum_top_position` on the site table. No position for Discover or Google News | `python3 -m toolkit.run sql overview --start D1 --end D2 \| grep -o 'SUM(sum_[a-z_]*position)'` shows the sums the report divides | Nov 2026, WEB, site table: 3.0 without `+ 1`, 4.0 with it. `sqlite3` on `SUM(sum_top_position)*1.0/SUM(impressions)`. The overview report gives `position_now` 4.0 |

## Other mistakes

Each of these happened in a real analysis session or a code review. Check a conclusion against this list before
giving it.

| Mistake | What went wrong | Do instead |
|---|---|---|
| **Seasonality from one year** | "Last year's same weeks barely moved, so this is not seasonal" - one earlier year. A third year showed the opposite shape. | Index the same window in three years. With fewer than three full years, say seasonality cannot be settled. |
| **Update timing as cause** | A fall that started after a core update was called "the update's impact". | Run `update_impact`: show which pages and queries moved inside the rollout window and whether they moved before it. Otherwise call it timing. |
| **Visibility called unchanged without checking** | "Impressions are flat, so visibility held" - distinct pages and queries with impressions had fallen sharply. | Run `reach` before any statement about visibility. |
| **Switching to own SQL silently** | The analysis moved from the named reports to hand-written queries without saying so. | Use the playbook or named report. If you must write SQL, say so at that point and save it with a header. |
| **Spike days left in** | A few spike days in the earlier period made the fall look several points larger than it was. | Run `outlier_days`. Show the change with and without the outliers. Exclude them only when the cause is named. |
| **Mixing search types** | Some figures were web-only and others all types, then compared. | One search type per answer, stated on every figure. |
| **Calendar-date year over year** | 1 Jan-30 Sep compared with 1 Jan-30 Sep a year earlier: a different weekday mix. | Compare the same dates 364 days back (`--compare yoy`). |
| **Per-day values over calendar days** | The export lags 2-3 days. Dividing by calendar days understated the latest period by about 10%. | Divide by the days that have data (the toolkit does this and says so in a note). |
| **Weeks by week number** | `%Y-%W` split the week across 31 Dec / 1 Jan into two half-weeks. | Group weeks by their Monday. |
| **"Position 11-20" missed 10.5** | `BETWEEN 11 AND 20` dropped average positions between 10 and 11. | Use `> 10 AND <= 20` for fractional averages. |
| **Footprint totals without anonymised rows** | Filtering anonymised queries out of the whole query also removed their clicks and pages. | Keep them in totals. Drop them only inside the distinct-query count. |
| **Several pages on a query called cannibalisation** | Co-occurrence was reported as competition. | Treat it as shared queries. Call it cannibalisation only when the pages' positions move against each other over time. |
| **Thresholds invented after the fact** | A change was called "significant" or "not meaningful" against a bar nobody set. | Rank the parts and give their shares. Say what the evidence reaches. |
| **Update dates taken from news sites** | A config said the December core update began on 2 Dec. Google's Search Status Dashboard says 24 Nov and listed an update the notes had missed. | Run `events sync` and use the dashboard's dates. Say where dates came from. |
| **Click-rate fall called a ranking loss** | "CTR fell, so rankings fell" - positions were unchanged. The fall was at the same position. | Run `ctr_drivers`: position mix (ranking) vs click rate at the same position (presentation). Then `devices`: a move to mobile lowers site CTR with no change on any device. On BigQuery, also `appearance`: a lost rich result. |
| **Old numbers silently replaced** | A known period's totals changed after a re-import and the new figures were reported as if comparable. | Run `check` first. If a known period changed, find out why before reporting. |
